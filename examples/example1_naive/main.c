/*
 * Example 1: periodic tasks without explicit core affinity.
 *
 * This example demonstrates task creation only. It intentionally does not
 * claim to demonstrate races, priority inversion, cache misses, or deadlines.
 */

#include <stdint.h>
#include <stdlib.h>

#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define TAG "EXAMPLE1_UNPINNED"

typedef struct {
    TickType_t period;
    uint32_t work_iterations;
} TaskConfig;

static TaskConfig control_config = {
    .period = pdMS_TO_TICKS(20),
    .work_iterations = 1800,
};
static TaskConfig sensor_config = {
    .period = pdMS_TO_TICKS(25),
    .work_iterations = 2500,
};
static TaskConfig comms_config = {
    .period = pdMS_TO_TICKS(40),
    .work_iterations = 3500,
};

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
        vTaskDelayUntil(&last_wake, config->period);
    }
}

void app_main(void)
{
    if (xTaskCreate(periodic_task, "control", 2048,
                    &control_config, 2, NULL) != pdPASS ||
        xTaskCreate(periodic_task, "sensor", 2048,
                    &sensor_config, 2, NULL) != pdPASS ||
        xTaskCreate(periodic_task, "comms", 2048,
                    &comms_config, 2, NULL) != pdPASS) {
        ESP_LOGE(TAG, "Task creation failed; workload is incomplete");
        abort();
    }

    ESP_LOGI(TAG, "Started three periodic tasks without explicit affinity");
}
