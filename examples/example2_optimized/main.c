/*
 * Example 2: periodic tasks with explicit affinity and mutex-protected data.
 *
 * Pinning is shown as a placement choice, not as a guaranteed performance
 * optimization. This example does not report comparative timing results.
 */

#include <stdint.h>
#include <inttypes.h>
#include <stdlib.h>

#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"

#define TAG "EXAMPLE2_AFFINITY"

typedef struct {
    TickType_t period;
    uint32_t work_iterations;
    int32_t counter_increment;
} TaskConfig;

static TaskConfig control_config = {
    .period = pdMS_TO_TICKS(20),
    .work_iterations = 1800,
    .counter_increment = 1,
};
static TaskConfig sensor_config = {
    .period = pdMS_TO_TICKS(25),
    .work_iterations = 2500,
    .counter_increment = 2,
};

static SemaphoreHandle_t data_mutex;
static int32_t shared_counter;

static void do_bounded_work(uint32_t iterations)
{
    volatile uint32_t checksum = 0;
    for (uint32_t i = 0; i < iterations; ++i) {
        checksum += i ^ (checksum << 1);
    }
    (void)checksum;
}

static void periodic_task(void *parameter)
{
    const TaskConfig *config = parameter;
    TickType_t last_wake = xTaskGetTickCount();

    for (;;) {
        do_bounded_work(config->work_iterations);

        if (xSemaphoreTake(data_mutex, pdMS_TO_TICKS(20)) == pdTRUE) {
            shared_counter += config->counter_increment;
            const int32_t counter_snapshot = shared_counter;
            xSemaphoreGive(data_mutex);
            ESP_LOGI(TAG, "Shared counter = %" PRId32, counter_snapshot);
        } else {
            ESP_LOGW(TAG, "Timed out waiting for shared-data mutex");
        }

        vTaskDelayUntil(&last_wake, config->period);
    }
}

void app_main(void)
{
    data_mutex = xSemaphoreCreateMutex();
    if (data_mutex == NULL) {
        ESP_LOGE(TAG, "Failed to create data mutex");
        return;
    }

    if (xTaskCreatePinnedToCore(periodic_task, "control", 2048,
                                &control_config, 2, NULL, 0) != pdPASS ||
        xTaskCreatePinnedToCore(periodic_task, "sensor", 2048,
                                &sensor_config, 2, NULL, 1) != pdPASS) {
        ESP_LOGE(TAG, "Task creation failed; workload is incomplete");
        abort();
    }

    ESP_LOGI(TAG, "Started tasks pinned to cores 0 and 1");
}
