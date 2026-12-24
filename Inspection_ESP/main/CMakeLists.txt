set(production_protocol "${CMAKE_CURRENT_LIST_DIR}/../../Production_ESP/main")
idf_component_register(SRCS "main.c" "inspection.c" "network_benchmark.c" "mqtt_benchmark.c" "relay.c" "relay_link.c"
        "firmware_update.c" "firmware_flash.c" "sleep_rules.c"
        "${production_protocol}/atr.c"
    INCLUDE_DIRS "." PRIV_INCLUDE_DIRS "${production_protocol}"
    PRIV_REQUIRES esp_timer esp_hw_support esp_driver_uart esp_wifi esp_event
    esp_netif nvs_flash lwip json mqtt tcp_transport mbedtls
    app_update esp_app_format bootloader_support esp_partition)
