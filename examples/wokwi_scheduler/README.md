# Wokwi FreeRTOS scheduling experiment

This project compares the same periodic workload in two placement modes on a
Wokwi ESP32 DevKit v1:

- `unpinned`: tasks are created with `xTaskCreate`.
- `pinned`: tasks use `xTaskCreatePinnedToCore` on the cores declared in
  `sketch.ino`.

The firmware uses three periodic tasks, equal task priorities, `vTaskDelayUntil`,
the same bounded CPU work in both modes, and two repetitions with the mode order
reversed. It records release/start/finish ticks, start/finish microseconds, and
the core observed at the start of each sample. The existing capture predates
version logging, so its framework versions are unknown and exact reproduction
is limited. The current sketch emits Arduino-ESP32 and ESP-IDF versions for
future captures; do not infer them retroactively. It does
not claim that pinning is universally faster or that the simulator reproduces
physical ESP32 cache or bus behavior.

## Run in the online simulator

1. Open [Wokwi's new ESP32 project](https://wokwi.com/projects/new/esp32).
2. Replace `sketch.ino` with this directory's file and `diagram.json` with the
   matching diagram.
3. Start the simulation and wait for `END,complete` in the Serial Monitor.
4. Save the complete Serial Monitor output as `wokwi_serial.log` in this
   directory. Keep the `META`, `DATA`, and `END` records.
5. From the seminar repository root, analyze the captured run:

   ```powershell
   python scripts\analyze_rtos_log.py `
     --input examples\wokwi_scheduler\wokwi_serial.log `
     --output-csv examples\wokwi_scheduler\summary.csv `
     --plot presentation\images\experiments\01_wokwi_scheduler_metrics.png
   ```

The two `repeat` values emitted by one simulation are paired workload phases,
not independent simulator runs. For independent replications, restart the
complete simulation and save each full capture under a distinct filename.
Analyze each capture separately and compare run-level summaries; do not
concatenate logs or treat periodic samples from one run as independent trials.

The output is derived from the run log. Missing or malformed records cause an
explicit error; the analysis does not manufacture replacement samples. Keep
the raw log, generated CSV, and chart together when publishing results. If the
simulator cannot complete, report the failure and do not use synthetic values
as a substitute for measured output.

## Results in the committed capture

The validated capture contains 144 timing records: 12 periodic samples per
task and placement in each of two runs. These are serial observations within
two executions, not 24 independent replications per task and placement. All
six task/placement summaries report zero deadline misses at tick resolution.
The unpinned samples were observed on both cores for each
task; pinned control, sensor, and communications samples were observed on
cores 0, 1, and 1 respectively. This confirms placement behavior for these
samples, not that no migration occurred between observations.

The CSV reports p95 elapsed start-to-finish intervals of 2,392/2,438 us (control),
3,505/5,945 us (sensor), and 4,748/7,665 us (communications), for
unpinned/pinned placement respectively. In this simulator run, pinning did not
reduce these observed elapsed intervals across all tasks. The period-interval
error standard deviation is 0 ticks except pinned sensor (0.44 ticks).
Interpret results as descriptive output from this short run, not a population
estimate.

Deadline misses are counted as `finish_tick > release_tick + period_ticks`;
the tick-based check has limited resolution. Elapsed duration is measured
from `finish_us - start_us` and can include preemption; it is not CPU time
or WCET. The CSV fields are `p95_elapsed_us` and `max_elapsed_us`; these
replace the former misleading `p95_execution_us` and `max_execution_us`.
Period error is calculated from differences
between consecutive start ticks within each repetition.

## Interpretation limits

This is a short, controlled scheduling demonstration inside Wokwi's virtual
ESP32 and Arduino FreeRTOS environment, not a physical-hardware benchmark or
formal schedulability proof. Simulator speed, Arduino/ESP-IDF versions,
background system tasks, and virtual peripherals can affect timing. The
captured core ID is evidence of where each sample began, not proof that a task
never migrated between samples. A result from this workload must not be
generalized to all ESP32 variants or workloads.
