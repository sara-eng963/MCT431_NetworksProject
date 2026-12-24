#include "inspection.h"
#include "network_benchmark.h"
#include "mqtt_benchmark.h"
#include "relay.h"
#include "firmware_update.h"
#include "sleep_rules.h"
#include "activity.h"
#include <errno.h>
#include <string.h>
#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/event_groups.h"
#include "driver/uart.h"
#include "esp_err.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "esp_sleep.h"
#include "esp_attr.h"
#include "esp_random.h"
#include "esp_wifi.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "nvs_flash.h"
#include "nvs.h"
#include "cJSON.h"
#include "lwip/sockets.h"
#include "lwip/tcp.h"

#define TCP_PORT 9000
#define WIFI_READY BIT0
/* The gateway sends a heartbeat every 0.5 s in a relay session. */
#define RELAY_SILENCE_US 5000000
/* A large firmware block can take many tries on a poor radio link. */
#define UPDATE_SILENCE_US 20000000
/* New firmware must be in contact with the gateway within this time, or B returns to the previous one. */
#define FIRMWARE_TRIAL_MS 120000
static EventGroupHandle_t wifi_events;
static inspection_t station;
static firmware_update_t firmware;
static volatile bool firmware_on_trial;
static int client=-1;
static bool socket_failed;
static bool relay_active;
/* With a key saved, TCP port 9000 accepts only encrypted sessions made with that key. */
static relay_link_t tcp_security;
static bool tcp_encrypted;

/* Survives deep sleep, but not a reset. The sensor is simulated: the gateway sets sensor_failed.
   A real sensor would be read before sleep_check(). */
static RTC_DATA_ATTR sleep_memory_t sleep_memory={.idle_s=SLEEP_DEFAULT_IDLE_S};
/* Where the network was last found, so a wake-up scans this channel first. */
static RTC_DATA_ATTR uint8_t wifi_channel;
static bool woke,resumed,gateway_settled,gateway_busy;
static volatile uint32_t activity_ms,wifi_changed_ms;

static int64_t silence_limit(void) { return firmware.active?UPDATE_SILENCE_US:RELAY_SILENCE_US; }
static uint32_t now_ms(void) { return (uint32_t)(esp_timer_get_time()/1000); }
void note_activity(void) { activity_ms=now_ms();resumed=false; }

static uint32_t trace32(const uint8_t *p) {
    return ((uint32_t)p[0]<<24)|((uint32_t)p[1]<<16)|((uint32_t)p[2]<<8)|p[3];
}

static void serial_line(const char *line) {
    uart_write_bytes(UART_NUM_0,line,strlen(line));
    uart_write_bytes(UART_NUM_0,"\n",1);
}
static void provision(wifi_config_t *config, mqtt_benchmark_config_t *mqtt, relay_config_t *relay) {
    nvs_handle_t storage;
    ESP_ERROR_CHECK(nvs_open("inspection",NVS_READWRITE,&storage));
    mqtt_benchmark_load(storage,mqtt);
    relay_load(storage,relay);
    size_t ssid_len=sizeof(config->sta.ssid),pass_len=sizeof(config->sta.password);
    esp_err_t ssid_result=nvs_get_str(storage,"ssid",(char *)config->sta.ssid,&ssid_len);
    esp_err_t pass_result=nvs_get_str(storage,"password",(char *)config->sta.password,&pass_len);
    bool saved=ssid_result==ESP_OK && pass_result==ESP_OK && config->sta.ssid[0];
    if (!saved) memset(config,0,sizeof(*config));
    /* B wakes up often, so the setup window is only open after a reset or power-on. */
    if (saved && woke) { nvs_close(storage);return; }
    /* A short USB setup window permits replacing credentials without erasing
       flash. Without a setup client, normal boots reuse the saved network. */
    serial_line(saved ? "{\"setup_required\":true,\"saved_network\":true}" :
                        "{\"setup_required\":true,\"saved_network\":false}");
    int64_t setup_deadline=esp_timer_get_time()+5000000;
    char line[416];size_t used=0;bool discard=false;
    while (1) {
        if (saved && esp_timer_get_time()>=setup_deadline) {
            nvs_close(storage);return;
        }
        uint8_t ch;
        if (uart_read_bytes(UART_NUM_0,&ch,1,pdMS_TO_TICKS(100))!=1) continue;
        if (ch=='\r') continue;
        if (ch!='\n') {
            if (used<sizeof(line)-1 && !discard) line[used++]=(char)ch;
            else discard=true;
            continue;
        }
        line[used]=0;
        cJSON *root=discard?NULL:cJSON_Parse(line);
        const cJSON *broker=cJSON_GetObjectItemCaseSensitive(root,"mqtt_benchmark");
        if (broker) {
            bool configured=saved && mqtt_benchmark_save(storage,broker,mqtt);
            cJSON_Delete(root);memset(line,0,sizeof(line));used=0;discard=false;
            if (configured) {
                nvs_close(storage);
                serial_line("{\"mqtt_benchmark_configured\":true}");
                return;
            }
            serial_line(saved ? "{\"error\":\"invalid_mqtt_benchmark_configuration\"}" :
                                "{\"error\":\"wifi_configuration_required\"}");
            continue;
        }
        const cJSON *link=cJSON_GetObjectItemCaseSensitive(root,"relay");
        if (link) {
            bool configured=saved && relay_save(storage,link,relay);
            cJSON_Delete(root);memset(line,0,sizeof(line));used=0;discard=false;
            if (configured) {
                nvs_close(storage);
                serial_line("{\"relay_configured\":true}");
                return;
            }
            serial_line(saved ? "{\"error\":\"invalid_relay_configuration\"}" :
                                "{\"error\":\"wifi_configuration_required\"}");
            continue;
        }
        const cJSON *ssid=cJSON_GetObjectItemCaseSensitive(root,"ssid");
        const cJSON *password=cJSON_GetObjectItemCaseSensitive(root,"password");
        bool valid=cJSON_IsString(ssid) && cJSON_IsString(password) &&
            strlen(ssid->valuestring)>0 && strlen(ssid->valuestring)<sizeof(config->sta.ssid) &&
            strlen(password->valuestring)<sizeof(config->sta.password);
        if (valid) {
            memset(config,0,sizeof(*config));
            memcpy(config->sta.ssid,ssid->valuestring,strlen(ssid->valuestring));
            memcpy(config->sta.password,password->valuestring,strlen(password->valuestring));
            ESP_ERROR_CHECK(nvs_set_str(storage,"ssid",ssid->valuestring));
            ESP_ERROR_CHECK(nvs_set_str(storage,"password",password->valuestring));
            ESP_ERROR_CHECK(nvs_commit(storage));
        }
        cJSON_Delete(root);memset(line,0,sizeof(line));used=0;discard=false;
        if (valid) { nvs_close(storage);serial_line("{\"provisioned\":true}");return; }
        serial_line("{\"error\":\"invalid_wifi_configuration\"}");
    }
}
static void network_event(void *arg,esp_event_base_t base,int32_t id,void *data) {
    (void)arg;
    if (base==WIFI_EVENT && id==WIFI_EVENT_STA_START) {
        /* The default of 120 ms per channel sometimes missed the router for several scans in a row. */
        wifi_scan_default_params_t scan=WIFI_SCAN_PARAMS_DEFAULT_CONFIG();
        scan.scan_time.active.min=150;scan.scan_time.active.max=300;
        (void)esp_wifi_set_scan_parameters(&scan);
        esp_wifi_connect();
    }
    else if (base==WIFI_EVENT && id==WIFI_EVENT_STA_DISCONNECTED) {
        wifi_event_sta_disconnected_t *event=data;
        char line[64];
        snprintf(line,sizeof(line),"{\"event\":\"wifi_lost\",\"reason\":%d}",event->reason);
        serial_line(line);
        if (xEventGroupClearBits(wifi_events,WIFI_READY)&WIFI_READY) wifi_changed_ms=now_ms();
        esp_wifi_connect();
    } else if (base==WIFI_EVENT && id==WIFI_EVENT_STA_CONNECTED) {
        wifi_channel=((wifi_event_sta_connected_t *)data)->channel;
    } else if (base==IP_EVENT && id==IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t *event=data;
        char line[96];
        snprintf(line,sizeof(line),"{\"ip\":\"" IPSTR "\",\"port\":%d}",IP2STR(&event->ip_info.ip),TCP_PORT);
        wifi_changed_ms=now_ms();
        serial_line(line);xEventGroupSetBits(wifi_events,WIFI_READY);
    }
}
static bool send_all(const uint8_t *p,size_t length) {
    while (length) {
        int count=send(client,p,length,0);
        if (count<0 && errno==EINTR) continue;
        if (count<=0) return false;
        p+=count;length-=(size_t)count;
    }
    return true;
}
static void send_frame(const uint8_t *p,size_t length) {
    uint8_t message[2+RELAY_MAX_SEALED]={(uint8_t)(length>>8),(uint8_t)length};
    memcpy(message+2,p,length);
    if (!send_all(message,length+2)) socket_failed=true;
}
static void send_message(const uint8_t *p,size_t length,void *context) {
    (void)context;
    if (length==20 && p[0]==INS_REPLY && p[9]==INS_COMPLETION && p[11]!=INS_NONE) {
        char line[180];
        uint64_t part=((uint64_t)trace32(p+12)<<32)|trace32(p+16);
        snprintf(line,sizeof(line),"{\"event\":\"inspection_completed\",\"job_id\":%lu,\"part_id\":\"%llu\",\"verdict\":\"%s\"}",
            (unsigned long)trace32(p+5),(unsigned long long)part,p[11]==INS_PASS?"PASS":"FAIL");
        serial_line(line);
    }
    if (relay_active) { (void)relay_send(p,length);return; }
    if (client<0 || socket_failed) return;
    if (length>RELAY_MAX_REPLY) { socket_failed=true;return; }
    if (!tcp_encrypted) { send_frame(p,length);return; }
    /* Nothing is sent before the gateway has proved that it has the key. */
    uint8_t sealed[RELAY_MAX_SEALED];
    size_t size=relay_link_seal(&tcp_security,p,length,sealed);
    if (size) send_frame(sealed,size);
}
static void put32(uint8_t *p,uint32_t value) {
    p[0]=(uint8_t)(value>>24);p[1]=(uint8_t)(value>>16);p[2]=(uint8_t)(value>>8);p[3]=(uint8_t)value;
}
/* Deep sleep turns off the radio and the processor. The timer then starts the program again. */
static void go_to_sleep(sleep_reason_t reason,uint16_t seconds,bool gateway) {
    static const char *const names[]={"none","idle","sensor","network"};
    if (gateway) {
        inspection_disconnect(&station);
        uint8_t notice[SLEEP_NOTICE_SIZE]={SLEEP_NOTICE};
        put32(notice+1,station.boot_id);notice[5]=(uint8_t)reason;
        notice[6]=(uint8_t)(seconds>>8);notice[7]=(uint8_t)seconds;
        send_message(notice,sizeof(notice),NULL);
        vTaskDelay(pdMS_TO_TICKS(relay_active?1500:300)); /* Let it reach the gateway. */
    }
    sleep_memory.last_reason=(uint8_t)reason;
    char line[96];
    snprintf(line,sizeof(line),"{\"event\":\"sleep\",\"reason\":\"%s\",\"seconds\":%u,\"awake_ms\":%lu}",
        names[reason],seconds,(unsigned long)now_ms());
    serial_line(line);
    if (client>=0) { shutdown(client,SHUT_RDWR);close(client); }
    firmware_update_end(&firmware);
    (void)esp_wifi_stop();
    (void)uart_wait_tx_done(UART_NUM_0,pdMS_TO_TICKS(200));
    ESP_ERROR_CHECK(esp_sleep_enable_timer_wakeup(seconds*1000000ULL));
    esp_deep_sleep_start();
}
static void sleep_if_needed(bool gateway) {
    uint32_t now=now_ms();uint16_t seconds;
    sleep_state_t state={.wifi=(xEventGroupGetBits(wifi_events)&WIFI_READY)!=0,.gateway=gateway,
        .settled=gateway_settled,.busy=gateway_busy,.relay=tcp_encrypted,.resumed=resumed,
        .on_trial=firmware_on_trial,.wifi_ms=now-wifi_changed_ms,.quiet_ms=now-activity_ms};
    /* A time stamp written after now was read would look 49 days old. */
    if ((int32_t)state.wifi_ms<0) state.wifi_ms=0;
    if ((int32_t)state.quiet_ms<0) state.quiet_ms=0;
    sleep_reason_t reason=sleep_check(&sleep_memory,&state,&seconds);
    if (reason!=SLEEP_NONE) go_to_sleep(reason,seconds,gateway);
}
static void trace_request(const uint8_t *payload,size_t used) {
    if (used!=21 || payload[0]!=INS_JOB) return;
    char line[180];
    uint64_t part=((uint64_t)trace32(payload+13)<<32)|trace32(payload+17);
    snprintf(line,sizeof(line),"{\"event\":\"inspection_request\",\"job_id\":%lu,\"batch_id\":%lu,\"part_id\":\"%llu\"}",
        (unsigned long)trace32(payload+5),(unsigned long)trace32(payload+9),(unsigned long long)part);
    serial_line(line);
}
/* Runs beside the main loop, so firmware that hangs or never finds the network is also given up.
   Firmware that crashes is given up by the bootloader at the next start. */
static void firmware_guard(void *arg) {
    (void)arg;
    vTaskDelay(pdMS_TO_TICKS(FIRMWARE_TRIAL_MS));
    if (firmware_on_trial) {
        serial_line("{\"event\":\"firmware_returned\",\"reason\":\"no_gateway\"}");
        vTaskDelay(pdMS_TO_TICKS(100));
        firmware_flash_go_back();
    }
    vTaskDelete(NULL);
}
/* Handles one message of the gateway. */
static void handle_payload(const uint8_t *payload,size_t size,int64_t now) {
    if (size==SLEEP_SETTINGS_SIZE && payload[0]==SLEEP_SETTINGS && trace32(payload+1)==station.boot_id) {
        if (sleep_apply(&sleep_memory,payload,size,&gateway_busy)) {
            uint8_t reply[SLEEP_SETTINGS_SIZE];
            memcpy(reply,payload,sizeof(reply));reply[0]=SLEEP_SETTINGS_REPLY;
            gateway_settled=true;
            send_message(reply,sizeof(reply),NULL);
        }
        return;
    }
    if (size && payload[0]!=INS_HEARTBEAT) note_activity();
    if (firmware_update_receive(&firmware,payload,size,(relay_active || tcp_encrypted) && station.state!=INS_BUSY)) {
        if (firmware.finished) {
            serial_line("{\"event\":\"firmware_received\"}");
            vTaskDelay(pdMS_TO_TICKS(1000)); /* Let the answer reach the gateway. */
            esp_restart();
        }
        return;
    }
    /* A heartbeat with this boot's number shows that messages pass both ways. */
    if (firmware_on_trial && size==5 && payload[0]==INS_HEARTBEAT && trace32(payload+1)==station.boot_id &&
        firmware_flash_confirm()) {
        firmware_on_trial=false;
        serial_line("{\"event\":\"firmware_confirmed\"}");
    }
    trace_request(payload,size);
    inspection_receive(&station,payload,size,now);
}
static void end_session(void) {
    gateway_settled=gateway_busy=false;
    firmware_update_end(&firmware);
    inspection_disconnect(&station);
}
/* Every 10 s while no gateway is connected, and when the internet broker connects or drops. */
static void report_health(void) {
    static int64_t reported;static bool online;
    int64_t now=esp_timer_get_time();
    if (reported && now-reported<10000000 && relay_connected()==online) return;
    reported=now;online=relay_connected();
    wifi_ap_record_t ap={0};(void)esp_wifi_sta_get_ap_info(&ap);
    char line[128];
    snprintf(line,sizeof(line),"{\"event\":\"health\",\"rssi\":%d,\"broker\":%s,\"free_heap\":%lu,\"lowest_heap\":%lu}",
        ap.rssi,online?"true":"false",(unsigned long)esp_get_free_heap_size(),(unsigned long)esp_get_minimum_free_heap_size());
    serial_line(line);
}
/* Same rules as a TCP session: one gateway, and any loss of it stops active work. */
static void relay_session(void) {
    static uint8_t payload[RELAY_MAX_MESSAGE];size_t size;
    int64_t heard=esp_timer_get_time();
    serial_line("{\"event\":\"relay_session_started\"}");
    relay_active=true;station.status_us=0;
    note_activity(); /* The first message was handled before this session began. */
    while (relay_connected() && esp_timer_get_time()-heard<silence_limit()) {
        relay_result_t result=relay_poll(payload,&size);
        if (result==RELAY_CLOSED) break;
        if (result==RELAY_STARTED) { end_session();station.status_us=0; }
        if (result==RELAY_STARTED || result==RELAY_MESSAGE) {
            heard=esp_timer_get_time();
            handle_payload(payload,size,heard);
        }
        inspection_tick(&station,esp_timer_get_time());
        sleep_if_needed(true);
    }
    relay_active=false;relay_end();
    end_session();
    serial_line("{\"event\":\"relay_session_ended\"}");
}
/* TCP keeps messages whole and in order, so a message that fails its check was not sent by the
   gateway. That ends the connection. */
static void receive_encrypted(const uint8_t *message,size_t length,int64_t *heard) {
    static uint8_t payload[RELAY_MAX_MESSAGE];
    uint8_t random[RELAY_NONCE_SIZE];size_t size;
    esp_fill_random(random,sizeof(random));
    relay_result_t result=relay_link_receive(&tcp_security,message,length,random,payload,&size);
    if (result==RELAY_REPLY) { send_frame(payload,size);return; }
    if (result!=RELAY_STARTED && result!=RELAY_MESSAGE) {
        if (result==RELAY_IGNORED) serial_line("{\"event\":\"tcp_message_refused\"}");
        socket_failed=true;return;
    }
    if (result==RELAY_STARTED) station.status_us=0;
    *heard=esp_timer_get_time();
    handle_payload(payload,size,*heard);
}
static void session(void) {
    static uint8_t payload[RELAY_MAX_MESSAGE];
    uint8_t prefix[2];size_t prefix_used=0,used=0,wanted=0;
    const size_t limit=tcp_encrypted?RELAY_MAX_MESSAGE:RELAY_MAX_REPLY;
    int64_t heard=esp_timer_get_time();
    socket_failed=false;station.status_us=0;
    while (!socket_failed && (xEventGroupGetBits(wifi_events)&WIFI_READY)) {
        /* A stranger, or a gateway that vanished, must not keep the only connection. */
        if (tcp_encrypted && esp_timer_get_time()-heard>=silence_limit()) break;
        fd_set read_set;FD_ZERO(&read_set);FD_SET(client,&read_set);
        struct timeval timeout={.tv_sec=0,.tv_usec=10000};
        int ready=select(client+1,&read_set,NULL,NULL,&timeout);
        if (ready<0) break;
        if (ready>0) {
            uint8_t input[512];int count=recv(client,input,sizeof(input),0);
            if (count<=0) break;
            for (int i=0;i<count && !socket_failed;i++) {
                if (prefix_used<2) {
                    prefix[prefix_used++]=input[i];
                    if (prefix_used==2) {
                        wanted=((size_t)prefix[0]<<8)|prefix[1];used=0;
                        if (!wanted || wanted>limit) socket_failed=true;
                    }
                } else {
                    payload[used++]=input[i];
                    if (used==wanted) {
                        if (tcp_encrypted) {
                            receive_encrypted(payload,used,&heard);
                        } else {
                            handle_payload(payload,used,esp_timer_get_time());
                        }
                        prefix_used=0;used=0;
                    }
                }
            }
        }
        inspection_tick(&station,esp_timer_get_time());
        sleep_if_needed(!tcp_encrypted || tcp_security.active);
    }
    relay_link_end(&tcp_security);
    end_session();
}
void app_main(void) {
    uart_config_t uart={.baud_rate=115200,.data_bits=UART_DATA_8_BITS,
        .parity=UART_PARITY_DISABLE,.stop_bits=UART_STOP_BITS_1,
        .flow_ctrl=UART_HW_FLOWCTRL_DISABLE,.source_clk=UART_SCLK_DEFAULT};
    ESP_ERROR_CHECK(uart_driver_install(UART_NUM_0,1024,512,0,NULL,0));
    ESP_ERROR_CHECK(uart_param_config(UART_NUM_0,&uart));
    ESP_ERROR_CHECK(uart_set_pin(UART_NUM_0,1,3,UART_PIN_NO_CHANGE,UART_PIN_NO_CHANGE));
    esp_err_t err=nvs_flash_init();
    if (err==ESP_ERR_NVS_NO_FREE_PAGES || err==ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());err=nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);
    woke=resumed=esp_sleep_get_wakeup_cause()==ESP_SLEEP_WAKEUP_TIMER;
    firmware_on_trial=firmware_flash_on_trial();
    if (firmware_on_trial && xTaskCreate(firmware_guard,"firmware_guard",4096,NULL,5,NULL)!=pdPASS) esp_restart();
    firmware_info_t running={0};firmware_flash_info(&running);
    char about[128];
    snprintf(about,sizeof(about),"{\"event\":\"firmware\",\"version\":\"%.32s\",\"slot\":%u,\"on_trial\":%s,\"returned\":%s}",
        running.version,running.slot,firmware_on_trial?"true":"false",running.returned?"true":"false");
    serial_line(about);
    static mqtt_benchmark_config_t mqtt;static relay_config_t relay;
    wifi_config_t config={0};provision(&config,&mqtt,&relay);
    wifi_events=xEventGroupCreate();
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_sta();
    wifi_init_config_t init=WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT,ESP_EVENT_ANY_ID,network_event,NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT,IP_EVENT_STA_GOT_IP,network_event,NULL));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    config.sta.channel=wifi_channel; /* 0 after a reset: no preference */
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA,&config));
    wifi_changed_ms=now_ms();
    ESP_ERROR_CHECK(esp_wifi_start());
    ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));
    uint32_t boot;do { boot=esp_random(); } while (!boot);
    inspection_init(&station,boot,send_message,NULL);
    firmware_update_init(&firmware,boot,send_message,NULL);
    if (!tcp_benchmark_start()) serial_line("{\"error\":\"benchmark_task\"}");
    if (!udp_benchmark_start()) serial_line("{\"error\":\"udp_benchmark_task\"}");
    if (!modbus_benchmark_start()) serial_line("{\"error\":\"modbus_benchmark_task\"}");
    if (!mqtt_benchmark_start(&mqtt)) serial_line("{\"error\":\"mqtt_benchmark_task\"}");
    tcp_encrypted=relay.uri[0]!=0;
    relay_link_init(&tcp_security,relay.key);
    if (!relay_start(&relay)) serial_line("{\"error\":\"relay_task\"}");
    int server=socket(AF_INET,SOCK_STREAM,IPPROTO_IP);
    if (server<0) { serial_line("{\"error\":\"socket\"}");return; }
    int reuse=1;setsockopt(server,SOL_SOCKET,SO_REUSEADDR,&reuse,sizeof(reuse));
    struct sockaddr_in address={.sin_family=AF_INET,.sin_port=htons(TCP_PORT),.sin_addr.s_addr=htonl(INADDR_ANY)};
    /* An attempt that the gateway gave up stays in this queue for up to 20 s. With room for only one,
       it kept the next attempts out for as long as B was awake. */
    if (bind(server,(struct sockaddr *)&address,sizeof(address))<0 || listen(server,5)<0) {
        serial_line("{\"error\":\"listen\"}");close(server);return;
    }
    while (1) {
        sleep_if_needed(false);
        if (!(xEventGroupWaitBits(wifi_events,WIFI_READY,pdFALSE,pdTRUE,pdMS_TO_TICKS(200))&WIFI_READY)) continue;
        report_health();
        /* Serve one gateway at a time, whichever link it uses. */
        static uint8_t first[RELAY_MAX_MESSAGE];size_t size;
        if (relay_poll(first,&size)==RELAY_STARTED) { relay_session();continue; }
        fd_set waiting;FD_ZERO(&waiting);FD_SET(server,&waiting);
        struct timeval now={0};
        if (select(server+1,&waiting,NULL,NULL,&now)<=0) continue;
        client=accept(server,NULL,NULL);
        if (client<0) { vTaskDelay(pdMS_TO_TICKS(100));continue; }
        int no_delay=1;
        setsockopt(client,IPPROTO_TCP,TCP_NODELAY,&no_delay,sizeof(no_delay));
        struct timeval send_timeout={.tv_sec=0,.tv_usec=200000};
        setsockopt(client,SOL_SOCKET,SO_SNDTIMEO,&send_timeout,sizeof(send_timeout));
        session();shutdown(client,SHUT_RDWR);close(client);client=-1;
    }
}
