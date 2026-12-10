/*
 * Example 3: queue-based communication, mutex protection, and a short portMUX
 * critical section. The portMUX API is specific to the ESP32 FreeRTOS port.
 */

#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"

#include <stdlib.h>

#define TAG "EXAMPLE3_SYNC"

static SemaphoreHandle_t data_mutex;
static SemaphoreHandle_t acknowledgement;
static QueueHandle_t data_queue;
static portMUX_TYPE counter_mux = portMUX_INITIALIZER_UNLOCKED;
static int protected_counter;
static int fast_counter;

static void producer_task(void *parameter)
{
    int data = 0;
    (void)parameter;

    for (;;) {
        if (xSemaphoreTake(acknowledgement, pdMS_TO_TICKS(1000)) != pdTRUE) {
            ESP_LOGW(TAG, "Acknowledgement timeout; skipping this cycle");
            vTaskDelay(pdMS_TO_TICKS(500));
            continue;
        }

        ++data;
        if (xQueueSend(data_queue, &data, 0) == pdTRUE) {
            ESP_LOGI(TAG, "Produced %d", data);
        } else {
            ESP_LOGW(TAG, "Queue full; dropped %d", data);
            if (xSemaphoreGive(acknowledgement) != pdTRUE) {
                ESP_LOGE(TAG, "Failed to restore producer permit");
            }
        }

        vTaskDelay(pdMS_TO_TICKS(500));
    }
}

static void consumer_task(void *parameter)
{
    int received_data;
    (void)parameter;

    for (;;) {
        if (xQueueReceive(data_queue, &received_data,
                          pdMS_TO_TICKS(100)) != pdTRUE) {
            continue;
        }

        if (xSemaphoreTake(data_mutex, pdMS_TO_TICKS(10)) == pdTRUE) {
            protected_counter += received_data;
            if (xSemaphoreGive(data_mutex) != pdTRUE) {
                ESP_LOGE(TAG, "Failed to release data mutex");
                abort();
            }
        } else {
            ESP_LOGW(TAG, "Mutex timeout; retrying item %d", received_data);
            if (xQueueSendToFront(data_queue, &received_data, 0) != pdTRUE) {
                ESP_LOGE(TAG, "Failed to requeue item after mutex timeout");
                abort();
            }
            continue;
        }

        ESP_LOGI(TAG, "Consumed %d", received_data);
        if (xSemaphoreGive(acknowledgement) != pdTRUE) {
            ESP_LOGE(TAG, "Failed to acknowledge consumed item");
            abort();
        }
    }
}

static void fast_access_task(void *parameter)
{
    (void)parameter;

    for (;;) {
        int should_log;
        int counter_snapshot;

        portENTER_CRITICAL(&counter_mux);
        ++fast_counter;
        should_log = fast_counter % 1000 == 0;
        counter_snapshot = fast_counter;
        portEXIT_CRITICAL(&counter_mux);

        if (should_log) {
            ESP_LOGI(TAG, "portMUX counter = %d", counter_snapshot);
        }

        vTaskDelay(pdMS_TO_TICKS(10));
    }
}

static void monitor_task(void *parameter)
{
    (void)parameter;

    for (;;) {
        int protected_snapshot;
        int fast_snapshot;

        vTaskDelay(pdMS_TO_TICKS(3000));

        if (xSemaphoreTake(data_mutex, pdMS_TO_TICKS(10)) == pdTRUE) {
            protected_snapshot = protected_counter;
            xSemaphoreGive(data_mutex);
            ESP_LOGI(TAG, "Mutex-protected counter = %d", protected_snapshot);
        } else {
            ESP_LOGW(TAG, "Timed out reading mutex-protected counter");
        }

        portENTER_CRITICAL(&counter_mux);
        fast_snapshot = fast_counter;
        portEXIT_CRITICAL(&counter_mux);
        ESP_LOGI(TAG, "portMUX counter snapshot = %d", fast_snapshot);
        ESP_LOGI(TAG, "Queue items waiting = %u",
                 (unsigned)uxQueueMessagesWaiting(data_queue));
    }
}

void app_main(void)
{
    data_mutex = xSemaphoreCreateMutex();
    acknowledgement = xSemaphoreCreateBinary();
    data_queue = xQueueCreate(5, sizeof(int));

    if (data_mutex == NULL || acknowledgement == NULL || data_queue == NULL) {
        ESP_LOGE(TAG, "Failed to create synchronization primitives");
        abort();
    }

    if (xSemaphoreGive(acknowledgement) != pdTRUE) {
        ESP_LOGE(TAG, "Failed to initialize producer permit");
        abort();
    }

    if (xTaskCreatePinnedToCore(producer_task, "producer", 2048, NULL, 10,
                                NULL, 0) != pdPASS ||
        xTaskCreatePinnedToCore(consumer_task, "consumer", 2048, NULL, 10,
                                NULL, 1) != pdPASS ||
        xTaskCreate(fast_access_task, "fast_access", 2048, NULL, 5,
                    NULL) != pdPASS ||
        xTaskCreate(monitor_task, "monitor", 2048, NULL, 1,
                    NULL) != pdPASS) {
        ESP_LOGE(TAG, "Task creation failed; synchronization demo is incomplete");
        abort();
    }
}
