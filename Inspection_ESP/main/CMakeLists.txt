set(production_protocol "${CMAKE_CURRENT_LIST_DIR}/../../Production_ESP/main")
idf_component_register(SRCS "main.c" "inspection.c" "network_benchmark.c" "mqtt_benchmark.c" "${production_protocol}/atr.c"
    INCLUDE_DIRS "." PRIV_INCLUDE_DIRS "${production_protocol}"
    PRIV_REQUIRES esp_timer esp_hw_support esp_driver_uart esp_wifi esp_event
    esp_netif nvs_flash lwip json mqtt)
