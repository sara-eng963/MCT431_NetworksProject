#ifndef NETWORK_BENCHMARK_H
#define NETWORK_BENCHMARK_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

bool benchmark_record_valid(const uint8_t *bytes, size_t size);
bool tcp_benchmark_start(void);
bool udp_benchmark_start(void);
bool modbus_benchmark_start(void);

#endif
