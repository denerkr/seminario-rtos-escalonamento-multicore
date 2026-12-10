#include <Arduino.h>
#include <esp_arduino_version.h>
#include <esp_idf_version.h>
#include <esp_timer.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>
#include <freertos/task.h>
#include <stdlib.h>

namespace {
constexpr uint8_t kRepetitions = 4;
constexpr uint32_t kLowWorkIterations = 30000;
constexpr uint32_t kMediumWorkIterations = 120000;
constexpr uint32_t kMediumDelayMs = 5;
constexpr uint32_t kHighDelayMs = 12;

struct Scenario {
  const char *mode;
  SemaphoreHandle_t resource;
  SemaphoreHandle_t startGate;
  SemaphoreHandle_t done;
  int64_t lowLockUs;
  int64_t lowUnlockUs;
  int64_t mediumStartUs;
  int64_t mediumFinishUs;
  int64_t highAttemptUs;
  int64_t highAcquiredUs;
};

void doWork(uint32_t iterations) {
  volatile uint32_t checksum = 0;
  for (uint32_t i = 0; i < iterations; ++i) {
    checksum += i ^ (checksum << 1);
  }
  (void)checksum;
}

void finishTask(Scenario *scenario) {
  if (xSemaphoreGive(scenario->done) != pdTRUE) {
    Serial.println("ERROR,done_signal_failed");
    abort();
  }
  vTaskDelete(nullptr);
}

void lowTask(void *parameter) {
  Scenario *scenario = static_cast<Scenario *>(parameter);
  if (xSemaphoreTake(scenario->startGate, portMAX_DELAY) != pdTRUE ||
      xSemaphoreTake(scenario->resource, portMAX_DELAY) != pdTRUE) {
    Serial.println("ERROR,low_lock_failed");
    abort();
  }

  scenario->lowLockUs = esp_timer_get_time();
  doWork(kLowWorkIterations);
  scenario->lowUnlockUs = esp_timer_get_time();
  if (xSemaphoreGive(scenario->resource) != pdTRUE) {
    Serial.println("ERROR,low_unlock_failed");
    abort();
  }
  finishTask(scenario);
}

void mediumTask(void *parameter) {
  Scenario *scenario = static_cast<Scenario *>(parameter);
  if (xSemaphoreTake(scenario->startGate, portMAX_DELAY) != pdTRUE) {
    Serial.println("ERROR,medium_start_failed");
    abort();
  }

  vTaskDelay(pdMS_TO_TICKS(kMediumDelayMs));
  scenario->mediumStartUs = esp_timer_get_time();
  doWork(kMediumWorkIterations);
  scenario->mediumFinishUs = esp_timer_get_time();
  finishTask(scenario);
}

void highTask(void *parameter) {
  Scenario *scenario = static_cast<Scenario *>(parameter);
  if (xSemaphoreTake(scenario->startGate, portMAX_DELAY) != pdTRUE) {
    Serial.println("ERROR,high_start_failed");
    abort();
  }

  vTaskDelay(pdMS_TO_TICKS(kHighDelayMs));
  scenario->highAttemptUs = esp_timer_get_time();
  if (xSemaphoreTake(scenario->resource, portMAX_DELAY) != pdTRUE) {
    Serial.println("ERROR,high_lock_failed");
    abort();
  }

  scenario->highAcquiredUs = esp_timer_get_time();
  if (xSemaphoreGive(scenario->resource) != pdTRUE) {
    Serial.println("ERROR,high_unlock_failed");
    abort();
  }
  finishTask(scenario);
}

void runScenario(const char *mode, uint8_t repeat) {
  Scenario scenario = {};
  scenario.mode = mode;
  scenario.resource =
      mode[0] == 'm' ? xSemaphoreCreateMutex() : xSemaphoreCreateBinary();
  scenario.startGate = xSemaphoreCreateCounting(3, 0);
  scenario.done = xSemaphoreCreateCounting(3, 0);

  if (scenario.resource == nullptr || scenario.startGate == nullptr ||
      scenario.done == nullptr) {
    Serial.println("ERROR,semaphore_creation_failed");
    abort();
  }
  if (mode[0] != 'm' && xSemaphoreGive(scenario.resource) != pdTRUE) {
    Serial.println("ERROR,binary_lock_initialization_failed");
    abort();
  }

  if (xTaskCreatePinnedToCore(lowTask, "low", 4096, &scenario, 1, nullptr,
                              0) != pdPASS ||
      xTaskCreatePinnedToCore(mediumTask, "medium", 4096, &scenario, 2,
                              nullptr, 0) != pdPASS ||
      xTaskCreatePinnedToCore(highTask, "high", 4096, &scenario, 3, nullptr,
                              0) != pdPASS) {
    Serial.println("ERROR,task_creation_failed");
    abort();
  }

  for (uint8_t i = 0; i < 3; ++i) {
    if (xSemaphoreGive(scenario.startGate) != pdTRUE) {
      Serial.println("ERROR,start_gate_failed");
      abort();
    }
  }
  for (uint8_t i = 0; i < 3; ++i) {
    if (xSemaphoreTake(scenario.done, portMAX_DELAY) != pdTRUE) {
      Serial.println("ERROR,completion_wait_failed");
      abort();
    }
  }

  const int64_t highWaitUs = scenario.highAcquiredUs - scenario.highAttemptUs;
  const int64_t lowHoldUs = scenario.lowUnlockUs - scenario.lowLockUs;
  const int64_t mediumWallUs =
      scenario.mediumFinishUs - scenario.mediumStartUs;
  Serial.printf("DATA,%s,%u,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld\n",
                scenario.mode, static_cast<unsigned>(repeat),
                static_cast<long long>(scenario.lowLockUs),
                static_cast<long long>(scenario.lowUnlockUs),
                static_cast<long long>(scenario.mediumStartUs),
                static_cast<long long>(scenario.mediumFinishUs),
                static_cast<long long>(scenario.highAttemptUs),
                static_cast<long long>(scenario.highAcquiredUs),
                static_cast<long long>(highWaitUs),
                static_cast<long long>(lowHoldUs));
  Serial.printf("SUMMARY,%s,%u,high_wait_us,%lld,low_hold_us,%lld,"
                "medium_wall_us,%lld\n",
                scenario.mode, static_cast<unsigned>(repeat),
                static_cast<long long>(highWaitUs),
                static_cast<long long>(lowHoldUs),
                static_cast<long long>(mediumWallUs));

  vSemaphoreDelete(scenario.done);
  vSemaphoreDelete(scenario.startGate);
  vSemaphoreDelete(scenario.resource);
}
}  // namespace

void setup() {
  Serial.begin(115200);
  Serial.printf("META,platform,Wokwi ESP32 DevKit v1\n");
  Serial.printf("META,arduino_esp32,%d.%d.%d\n", ESP_ARDUINO_VERSION_MAJOR,
                ESP_ARDUINO_VERSION_MINOR, ESP_ARDUINO_VERSION_PATCH);
  Serial.printf("META,esp_idf,%d.%d.%d\n", ESP_IDF_VERSION_MAJOR,
                ESP_IDF_VERSION_MINOR, ESP_IDF_VERSION_PATCH);
  Serial.println(
      "DATA,mode,repeat,low_lock_us,low_unlock_us,medium_start_us,"
      "medium_finish_us,high_attempt_us,high_acquired_us,high_wait_us,"
      "low_hold_us");

  for (uint8_t repeat = 0; repeat < kRepetitions; ++repeat) {
    if (repeat % 2 == 0) {
      runScenario("mutex", repeat);
      runScenario("binary", repeat);
    } else {
      runScenario("binary", repeat);
      runScenario("mutex", repeat);
    }
  }
  Serial.println("END,complete");
}

void loop() {
  vTaskDelay(portMAX_DELAY);
}
