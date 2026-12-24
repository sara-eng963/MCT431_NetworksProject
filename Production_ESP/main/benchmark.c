#include "benchmark.h"

bool benchmark_payload_valid(const atr_record_t *record)
{
    if (!record || record->test_id == 0) return false;
    if (record->payload_len != 16 && record->payload_len != 64 && record->payload_len != 128) {
        return false;
    }
    for (uint16_t i = 0; i < record->payload_len; i++) {
        if (record->payload[i] != (uint8_t)(record->seq + i)) return false;
    }
    return true;
}
