#include "benchmark.h"
#include <stdio.h>
#include <stdlib.h>

#define CHECK(condition) do { if (!(condition)) { \
    fprintf(stderr, "line %d: %s\n", __LINE__, #condition); exit(1); } } while (0)

static atr_record_t decode(uint16_t id, uint32_t seq, uint16_t size, int damage)
{
    static uint8_t payload[128], wire[138];
    atr_record_t record;
    size_t length;
    for (unsigned i = 0; i < size; i++) payload[i] = (uint8_t)(seq + i);
    if (damage) payload[size - 1] ^= 1;
    CHECK(atr_encode(id, seq, payload, size, wire, sizeof(wire), &length));
    CHECK(atr_decode(wire, length, &record));
    return record;
}

int main(void)
{
    const uint16_t sizes[] = {16, 64, 128};
    for (unsigned i = 0; i < 3; i++) {
        atr_record_t good = decode(7, 499, sizes[i], 0);
        atr_record_t bad;
        CHECK(benchmark_payload_valid(&good));
        bad = decode(7, 499, sizes[i], 1);   /* valid CRC, wrong bytes */
        CHECK(!benchmark_payload_valid(&bad));
    }
    atr_record_t production = decode(0, 5, 16, 0);
    CHECK(!benchmark_payload_valid(&production));
    atr_record_t odd_size = decode(7, 5, 32, 0);
    CHECK(!benchmark_payload_valid(&odd_size));
    CHECK(!benchmark_payload_valid(NULL));
    return 0;
}
