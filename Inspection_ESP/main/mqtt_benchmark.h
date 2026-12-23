#ifndef MQTT_BENCHMARK_H
#define MQTT_BENCHMARK_H

#include <stdbool.h>
#include "cJSON.h"
#include "nvs.h"

typedef struct {
    char uri[96];
    char username[33];
    char password[65];
} mqtt_benchmark_config_t;

void mqtt_benchmark_load(nvs_handle_t storage, mqtt_benchmark_config_t *config);
bool mqtt_benchmark_save(nvs_handle_t storage, const cJSON *object,
                         mqtt_benchmark_config_t *config);
bool mqtt_benchmark_start(const mqtt_benchmark_config_t *config);

#endif
