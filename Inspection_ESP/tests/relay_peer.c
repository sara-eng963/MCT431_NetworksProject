/* Runs the board's relay code on the PC. Reads one command per line, prints the result as hex. */
#include "relay_link.h"
#include <stdio.h>
#include <string.h>

static size_t from_hex(const char *text, uint8_t *bytes, size_t capacity)
{
    size_t size = 0;
    unsigned value;
    while (size < capacity && sscanf(text + 2 * size, "%2x", &value) == 1) bytes[size++] = (uint8_t)value;
    return size;
}

static void print(const char *name, const uint8_t *bytes, size_t size)
{
    printf("%s ", name);
    for (size_t index = 0; index < size; ++index) printf("%02x", bytes[index]);
    printf("\n");
    fflush(stdout);
}

int main(void)
{
    static const char *const names[] = {"ignored", "reply", "started", "message", "closed"};
    static relay_link_t link;
    char line[600];
    uint8_t input[256], output[RELAY_MAX_MESSAGE], random[RELAY_NONCE_SIZE] = {0};
    while (fgets(line, sizeof(line), stdin)) {
        size_t size = from_hex(line + 2, input, sizeof(input)), written = 0;
        if (line[0] == 'k') {
            relay_link_init(&link, input);
            print("ready", NULL, 0);
        } else if (line[0] == 'r') {
            random[0]++; /* A different answer for every new handshake. */
            relay_result_t result = relay_link_receive(&link, input, size, random, output, &written);
            print(names[result], output, written);
        } else {
            written = relay_link_seal(&link, input, size, output);
            print("sealed", output, written);
        }
    }
    return 0;
}
