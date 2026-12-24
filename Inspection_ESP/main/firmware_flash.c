#include "firmware_update.h"
#include <string.h>
#include "esp_app_desc.h"
#include "esp_app_format.h"
#include "esp_ota_ops.h"

static esp_ota_handle_t handle;
static const esp_partition_t *target;

void firmware_flash_info(firmware_info_t *info)
{
    info->slot = (uint8_t)(esp_ota_get_running_partition()->subtype - ESP_PARTITION_SUBTYPE_APP_OTA_MIN);
    info->returned = esp_ota_get_last_invalid_partition() != NULL;
    memcpy(info->version, esp_app_get_description()->version, sizeof(info->version));
}

firmware_result_t firmware_flash_begin(uint32_t size)
{
    target = esp_ota_get_next_update_partition(NULL);
    if (!target || size > target->size) return FIRMWARE_WRONG;
    /* Sequential writes erase one sector at a time, so status messages continue during the update. */
    return esp_ota_begin(target, OTA_WITH_SEQUENTIAL_WRITES, &handle) == ESP_OK ? FIRMWARE_OK : FIRMWARE_FLASH;
}

/* The first block holds the project name, so firmware for ESP32 A is refused before it is written. */
static bool made_for_this_station(const uint8_t *data, size_t size)
{
    esp_app_desc_t description;
    const size_t start = sizeof(esp_image_header_t) + sizeof(esp_image_segment_header_t);
    if (size < start + sizeof(description) || data[0] != ESP_IMAGE_HEADER_MAGIC) return false;
    memcpy(&description, data + start, sizeof(description));
    return description.magic_word == ESP_APP_DESC_MAGIC_WORD &&
        strncmp(description.project_name, esp_app_get_description()->project_name,
                sizeof(description.project_name)) == 0;
}

firmware_result_t firmware_flash_write(uint32_t offset, const uint8_t *data, size_t size)
{
    if (!offset && !made_for_this_station(data, size)) return FIRMWARE_WRONG;
    return esp_ota_write(handle, data, size) == ESP_OK ? FIRMWARE_OK : FIRMWARE_FLASH;
}

firmware_result_t firmware_flash_finish(void)
{
    /* esp_ota_end checks the SHA-256 at the end of the image. */
    if (esp_ota_end(handle) != ESP_OK) return FIRMWARE_DAMAGED;
    return esp_ota_set_boot_partition(target) == ESP_OK ? FIRMWARE_OK : FIRMWARE_FLASH;
}

void firmware_flash_abort(void)
{
    (void)esp_ota_abort(handle);
}

bool firmware_flash_on_trial(void)
{
    esp_ota_img_states_t state;
    return esp_ota_get_state_partition(esp_ota_get_running_partition(), &state) == ESP_OK &&
        state == ESP_OTA_IMG_PENDING_VERIFY;
}

bool firmware_flash_confirm(void)
{
    return esp_ota_mark_app_valid_cancel_rollback() == ESP_OK;
}

void firmware_flash_go_back(void)
{
    esp_ota_mark_app_invalid_rollback_and_reboot();
}
