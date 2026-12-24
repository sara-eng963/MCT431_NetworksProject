#ifndef BENCHMARK_H
#define BENCHMARK_H

#include <stdbool.h>
#include "atr.h"

/* True when a CRC-checked record is a benchmark record (nonzero test_id) with a
   matrix payload size and the expected bytes payload[i] = (seq + i) mod 256. */
bool benchmark_payload_valid(const atr_record_t *record);

#endif
