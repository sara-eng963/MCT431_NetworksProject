#include "network_benchmark.h"
#include "atr.h"
#include "activity.h"

#include <errno.h>
#include <string.h>
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lwip/sockets.h"
#include "lwip/tcp.h"

#define TCP_BENCHMARK_PORT 9001
#define UDP_BENCHMARK_PORT 9002
#define MODBUS_BENCHMARK_PORT 502
#define BENCHMARK_MAX_PAYLOAD 128
#define BENCHMARK_MAX_RECORD (ATR_HEADER_SIZE + BENCHMARK_MAX_PAYLOAD + ATR_CRC_SIZE)
#define MODBUS_MAX_PDU 253
#define MODBUS_UNIT 1
#define MODBUS_READ 0x03
#define MODBUS_WRITE 0x10
#define MODBUS_REQUEST_ADDRESS 0
#define MODBUS_RESULT_ADDRESS 100
#define MODBUS_RESULT_REGISTERS (1 + BENCHMARK_MAX_RECORD / 2)

static const char *TAG = "network_benchmark";

static bool receive_exact(int client, uint8_t *buffer, size_t remaining)
{
    while (remaining) {
        ssize_t received = recv(client, buffer, remaining, 0);
        if (received < 0 && errno == EINTR) continue;
        if (received <= 0) return false;
        buffer += received;
        remaining -= (size_t)received;
    }
    return true;
}

static bool send_exact(int client, const uint8_t *buffer, size_t remaining)
{
    while (remaining) {
        ssize_t sent = send(client, buffer, remaining, 0);
        if (sent < 0 && errno == EINTR) continue;
        if (sent <= 0) return false;
        buffer += sent;
        remaining -= (size_t)sent;
    }
    return true;
}

bool benchmark_record_valid(const uint8_t *bytes, size_t size)
{
    atr_record_t record;
    if (!atr_decode(bytes, size, &record) || record.test_id == 0) return false;
    if (record.payload_len != 16 && record.payload_len != 64 && record.payload_len != 128) {
        return false;
    }
    for (uint16_t index = 0; index < record.payload_len; ++index) {
        if (record.payload[index] != (uint8_t)(record.seq + index)) return false;
    }
    note_activity();
    return true;
}

static void serve_records(int client)
{
    uint8_t frame[2 + BENCHMARK_MAX_RECORD];
    while (receive_exact(client, frame, 2)) {
        size_t size = ((size_t)frame[0] << 8) | frame[1];
        if (size < ATR_HEADER_SIZE + ATR_CRC_SIZE || size > BENCHMARK_MAX_RECORD) return;
        if (!receive_exact(client, frame + 2, size)) return;
        if (benchmark_record_valid(frame + 2, size) && !send_exact(client, frame, 2 + size)) return;
    }
}

static uint16_t get_u16(const uint8_t *bytes)
{
    return ((uint16_t)bytes[0] << 8) | bytes[1];
}

static size_t modbus_exception(uint8_t *pdu, uint8_t code)
{
    pdu[0] |= 0x80;
    pdu[1] = code;
    return 2;
}

static size_t modbus_response(uint8_t *pdu, size_t size, uint8_t *result)
{
    if (pdu[0] != MODBUS_READ && pdu[0] != MODBUS_WRITE) {
        return modbus_exception(pdu, 1);
    }
    if (size < 5) return modbus_exception(pdu, 3);
    uint16_t address = get_u16(pdu + 1);
    uint16_t quantity = get_u16(pdu + 3);
    if (pdu[0] == MODBUS_WRITE) {
        if (address != MODBUS_REQUEST_ADDRESS) return modbus_exception(pdu, 2);
        if (quantity != 13 && quantity != 37 && quantity != 69) {
            return modbus_exception(pdu, 3);
        }
        size_t count = quantity * 2U;
        if (size != 6U + count || pdu[5] != count) return modbus_exception(pdu, 3);
        memset(result, 0, 2U * MODBUS_RESULT_REGISTERS);
        if (benchmark_record_valid(pdu + 6, count)) {
            result[1] = 1; // The following registers contain the validated ATR.
            memcpy(result + 2, pdu + 6, count);
        } else {
            result[1] = 2; // Rejected ATR. The write transaction itself succeeded.
        }
        return 5;
    }
    if (size != 5 || !quantity || quantity > MODBUS_RESULT_REGISTERS) {
        return modbus_exception(pdu, 3);
    }
    if (address < MODBUS_RESULT_ADDRESS ||
        (unsigned)address + quantity > MODBUS_RESULT_ADDRESS + MODBUS_RESULT_REGISTERS) {
        return modbus_exception(pdu, 2);
    }
    size_t count = quantity * 2U;
    pdu[1] = (uint8_t)count;
    memcpy(pdu + 2, result + 2U * (address - MODBUS_RESULT_ADDRESS), count);
    return 2 + count;
}

static void serve_modbus(int client)
{
    uint8_t frame[7 + MODBUS_MAX_PDU];
    uint8_t result[2 * MODBUS_RESULT_REGISTERS] = {0};
    while (receive_exact(client, frame, 7)) {
        // MBAP length includes the unit identifier and the PDU.
        uint16_t length = get_u16(frame + 4);
        if (get_u16(frame + 2) != 0 || length < 2 || length > 1 + MODBUS_MAX_PDU ||
            frame[6] != MODBUS_UNIT) {
            return;
        }
        if (!receive_exact(client, frame + 7, length - 1)) return;
        size_t response = modbus_response(frame + 7, length - 1, result);
        frame[4] = (uint8_t)((response + 1) >> 8);
        frame[5] = (uint8_t)(response + 1);
        if (!send_exact(client, frame, 7 + response)) return;
    }
}

typedef struct {
    uint16_t port;
    void (*serve)(int);
} benchmark_listener_t;

static const benchmark_listener_t tcp_listener = {TCP_BENCHMARK_PORT, serve_records};
static const benchmark_listener_t modbus_listener = {MODBUS_BENCHMARK_PORT, serve_modbus};

static void benchmark_listener_task(void *context)
{
    const benchmark_listener_t *listener = context;
    int server = socket(AF_INET, SOCK_STREAM, IPPROTO_IP);
    if (server < 0) {
        ESP_LOGE(TAG, "Cannot create benchmark socket: %d", errno);
        vTaskDelete(NULL);
        return;
    }

    int enabled = 1;
    setsockopt(server, SOL_SOCKET, SO_REUSEADDR, &enabled, sizeof(enabled));
    struct sockaddr_in address = {
        .sin_family = AF_INET,
        .sin_port = htons(listener->port),
        .sin_addr.s_addr = htonl(INADDR_ANY),
    };
    if (bind(server, (struct sockaddr *)&address, sizeof(address)) < 0 || listen(server, 1) < 0) {
        ESP_LOGE(TAG, "Cannot listen on TCP port %d: %d", listener->port, errno);
        close(server);
        vTaskDelete(NULL);
        return;
    }
    ESP_LOGI(TAG, "Listening on TCP port %d", listener->port);

    struct timeval timeout = {.tv_sec = 3};
    for (;;) {
        int client = accept(server, NULL, NULL);
        if (client < 0) {
            vTaskDelay(pdMS_TO_TICKS(100));
            continue;
        }
        setsockopt(client, IPPROTO_TCP, TCP_NODELAY, &enabled, sizeof(enabled));
        if (setsockopt(client, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout)) == 0 &&
            setsockopt(client, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof(timeout)) == 0) {
            listener->serve(client);
        }
        close(client);
    }
}

bool tcp_benchmark_start(void)
{
    return xTaskCreate(benchmark_listener_task, "tcp_benchmark", 4096, (void *)&tcp_listener,
                       tskIDLE_PRIORITY + 1, NULL)
        == pdPASS;
}

bool modbus_benchmark_start(void)
{
    return xTaskCreate(benchmark_listener_task, "modbus_bench", 4096, (void *)&modbus_listener,
                       tskIDLE_PRIORITY + 1, NULL) == pdPASS;
}

static void udp_benchmark_task(void *context)
{
    (void)context;
    int server = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    if (server < 0) {
        ESP_LOGE(TAG, "Cannot create UDP socket: %d", errno);
        vTaskDelete(NULL);
        return;
    }
    struct sockaddr_in address = {
        .sin_family = AF_INET,
        .sin_port = htons(UDP_BENCHMARK_PORT),
        .sin_addr.s_addr = htonl(INADDR_ANY),
    };
    if (bind(server, (struct sockaddr *)&address, sizeof(address)) < 0) {
        ESP_LOGE(TAG, "Cannot bind UDP port %d: %d", UDP_BENCHMARK_PORT, errno);
        close(server);
        vTaskDelete(NULL);
        return;
    }
    ESP_LOGI(TAG, "Listening on UDP port %d", UDP_BENCHMARK_PORT);

    // The extra byte makes a truncated oversized datagram distinguishable from a valid record.
    uint8_t record[BENCHMARK_MAX_RECORD + 1];
    for (;;) {
        struct sockaddr_in peer;
        socklen_t peer_length = sizeof(peer);
        ssize_t received = recvfrom(server, record, sizeof(record), 0,
                                    (struct sockaddr *)&peer, &peer_length);
        if (received < 0) {
            if (errno != EINTR) vTaskDelay(pdMS_TO_TICKS(100));
            continue;
        }
        if (received <= BENCHMARK_MAX_RECORD && benchmark_record_valid(record, (size_t)received)) {
            sendto(server, record, (size_t)received, 0, (struct sockaddr *)&peer, peer_length);
        }
    }
}

bool udp_benchmark_start(void)
{
    return xTaskCreate(udp_benchmark_task, "udp_benchmark", 4096, NULL, tskIDLE_PRIORITY + 1, NULL)
        == pdPASS;
}
