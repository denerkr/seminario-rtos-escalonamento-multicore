#include <Arduino.h>
#include "esp_arduino_version.h"
#include "esp_idf_version.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"

namespace {
constexpr uint8_t kTaskCount = 3;
constexpr uint8_t kRepeatCount = 2;
constexpr uint8_t kSamplesPerTask = 12;

enum class Placement : uint8_t {
  Unpinned,
  Pinned,
};

struct TaskSpec {
  const char *name;
  uint16_t periodMs;
  uint32_t workIterations;
  BaseType_t core;
};

struct Sample {
  TickType_t periodTicks;
  TickType_t releaseTick;
  TickType_t startTick;
  TickType_t finishTick;
  int64_t startUs;
  int64_t finishUs;
  int core;
};

struct TaskArgument {
  Placement placement;
  uint8_t repeat;
  uint8_t taskIndex;
};

constexpr TaskSpec kTasks[kTaskCount] = {
    {"control", 20, 1800, 0},
    {"sensor", 25, 2500, 1},
    {"comms", 40, 3500, 1},
};

Sample samples[kTaskCount][kSamplesPerTask];
TaskArgument taskArguments[kTaskCount];
SemaphoreHandle_t phaseComplete = nullptr;

const char *placementName(Placement placement) {
  return placement == Placement::Pinned ? "pinned" : "unpinned";
}

void doWork(uint32_t iterations) {
  volatile uint32_t checksum = 0;
  for (uint32_t i = 0; i < iterations; ++i) {
    checksum += i ^ (checksum << 1);
  }
  (void)checksum;
}

void periodicTask(void *parameter) {
  const TaskArgument argument = *static_cast<TaskArgument *>(parameter);
  const TaskSpec &spec = kTasks[argument.taskIndex];
  const TickType_t periodTicks = pdMS_TO_TICKS(spec.periodMs);
  TickType_t previousWake = xTaskGetTickCount();

  for (uint8_t sequence = 0; sequence < kSamplesPerTask; ++sequence) {
    Sample &sample = samples[argument.taskIndex][sequence];
    sample.periodTicks = periodTicks;
    sample.releaseTick = previousWake;
    sample.startTick = xTaskGetTickCount();
    sample.startUs = esp_timer_get_time();
    sample.core = xPortGetCoreID();
    doWork(spec.workIterations);
    sample.finishUs = esp_timer_get_time();
    sample.finishTick = xTaskGetTickCount();

    if (sequence + 1 < kSamplesPerTask) {
      vTaskDelayUntil(&previousWake, periodTicks);
    }
  }

  xSemaphoreGive(phaseComplete);
  vTaskDelete(nullptr);
}

void runPhase(Placement placement, uint8_t repeat) {
  for (uint8_t taskIndex = 0; taskIndex < kTaskCount; ++taskIndex) {
    taskArguments[taskIndex] = {placement, repeat, taskIndex};
    const TaskSpec &spec = kTasks[taskIndex];
    BaseType_t created;
    if (placement == Placement::Pinned) {
      created = xTaskCreatePinnedToCore(
          periodicTask, spec.name, 4096, &taskArguments[taskIndex], 2, nullptr,
          spec.core);
    } else {
      created = xTaskCreate(periodicTask, spec.name, 4096,
                            &taskArguments[taskIndex], 2, nullptr);
    }

    if (created != pdPASS) {
      Serial.printf("ERROR,task_creation_failed,%s\n", spec.name);
      abort();
    }
  }

  for (uint8_t taskIndex = 0; taskIndex < kTaskCount; ++taskIndex) {
    if (xSemaphoreTake(phaseComplete, portMAX_DELAY) != pdTRUE) {
      Serial.println("ERROR,phase_barrier_failed");
      abort();
    }
  }

  for (uint8_t taskIndex = 0; taskIndex < kTaskCount; ++taskIndex) {
    const TaskSpec &spec = kTasks[taskIndex];
    for (uint8_t sequence = 0; sequence < kSamplesPerTask; ++sequence) {
      const Sample &sample = samples[taskIndex][sequence];
      Serial.printf("DATA,%s,%u,%s,%u,%lu,%lu,%lu,%lu,%lld,%lld,%d\n",
                    placementName(placement), repeat, spec.name, sequence,
                    static_cast<unsigned long>(sample.periodTicks),
                    static_cast<unsigned long>(sample.releaseTick),
                    static_cast<unsigned long>(sample.startTick),
                    static_cast<unsigned long>(sample.finishTick),
                    static_cast<long long>(sample.startUs),
                    static_cast<long long>(sample.finishUs), sample.core);
    }
  }
}
}  // namespace

void setup() {
  Serial.begin(115200);
  phaseComplete = xSemaphoreCreateCounting(kTaskCount, 0);
  if (phaseComplete == nullptr) {
    Serial.println("ERROR,semaphore_creation_failed");
    abort();
  }

  Serial.println("META,platform,Wokwi ESP32 DevKit v1");
  Serial.println("META,framework,Arduino ESP32 FreeRTOS");
  Serial.printf("META,arduino_esp32,%d.%d.%d\n", ESP_ARDUINO_VERSION_MAJOR,
                ESP_ARDUINO_VERSION_MINOR, ESP_ARDUINO_VERSION_PATCH);
  Serial.printf("META,esp_idf,%d.%d.%d\n", ESP_IDF_VERSION_MAJOR,
                ESP_IDF_VERSION_MINOR, ESP_IDF_VERSION_PATCH);
  Serial.println(
      "DATA,placement,repeat,task,sequence,period_ticks,release_tick,start_tick,"
      "finish_tick,start_us,finish_us,core");

  for (uint8_t repeat = 0; repeat < kRepeatCount; ++repeat) {
    if (repeat % 2 == 0) {
      runPhase(Placement::Unpinned, repeat);
      runPhase(Placement::Pinned, repeat);
    } else {
      runPhase(Placement::Pinned, repeat);
      runPhase(Placement::Unpinned, repeat);
    }
  }
  Serial.println("END,complete");
}

void loop() {
  vTaskDelay(portMAX_DELAY);
}
