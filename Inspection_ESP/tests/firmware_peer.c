/* Runs the board's update rules on the PC with a pretend flash. Reads one message per line as hex
   ("-" while updates are not allowed, "end" when the link ends) and prints the answers as hex. */
#include "firmware_update.h"
#include <stdio.h>
#include <string.h>

static uint8_t flash[8192];
static uint32_t used;

void firmware_flash_info(firmware_info_t *info)
{
    info->slot = 1;
    info->returned = true;
    memcpy(info->version, "1.2.3", 6);
}
firmware_result_t firmware_flash_begin(uint32_t size)
{
    used = 0;
    return size > sizeof(flash) ? FIRMWARE_WRONG : FIRMWARE_OK;
}
firmware_result_t firmware_flash_write(uint32_t offset, const uint8_t *data, size_t size)
{
    if (!offset && data[0] != 0xe9) return FIRMWARE_WRONG;
    if (offset != used) return FIRMWARE_FLASH;
    memcpy(flash + used, data, size);
    used += (uint32_t)size;
    return FIRMWARE_OK;
}
firmware_result_t firmware_flash_finish(void)
{
    if (flash[used - 1] == 0xff) return FIRMWARE_DAMAGED;
    printf("flash ");
    for (uint32_t index = 0; index < used; ++index) printf("%02x", flash[index]);
    printf(" ");
    return FIRMWARE_OK;
}
void firmware_flash_abort(void) { printf("dropped "); }

static void answer(const uint8_t *message, size_t size, void *context)
{
    (void)context;
    for (size_t index = 0; index < size; ++index) printf("%02x", message[index]);
    printf(" ");
}

int main(void)
{
    static firmware_update_t update;
    static char line[3000];
    static uint8_t message[1400];
    firmware_update_init(&update, 7, answer, NULL);
    while (fgets(line, sizeof(line), stdin)) {
        const char *text = line[0] == '-' ? line + 1 : line;
        size_t size = 0;
        unsigned value;
        while (size < sizeof(message) && sscanf(text + 2 * size, "%2x", &value) == 1) message[size++] = (uint8_t)value;
        if (strncmp(line, "end", 3) == 0) firmware_update_end(&update);
        else if (!firmware_update_receive(&update, message, size, line[0] != '-')) printf("other ");
        printf("\n");
        fflush(stdout);
    }
    return 0;
}
