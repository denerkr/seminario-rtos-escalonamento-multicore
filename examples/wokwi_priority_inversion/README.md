# Priority inheritance experiment (Wokwi)

This deterministic ESP32 simulation compares a FreeRTOS mutex with a binary
semaphore used as a lock. Three tasks are pinned to core 0:

- low priority holds the resource while performing a fixed CPU workload;
- medium priority starts after 5 ms and performs a larger fixed workload;
- high priority requests the resource after 12 ms.

The medium task can preempt the low-priority owner after the high-priority task
blocks. A mutex can temporarily inherit the high priority; a binary semaphore
does not provide mutex ownership or priority inheritance. The experiment
measures the high-priority task's observed wait, the owner's hold time, and the
medium task's elapsed time. It uses no random input.

## Run and capture

1. Open a new Wokwi ESP32 project and replace `sketch.ino` and `diagram.json`
   with the files in this directory.
2. Run until `END,complete` appears in the Serial Monitor.
3. Save the complete monitor output as `wokwi_serial.log` here.
4. From the repository root, install plotting dependencies and generate the
   derived CSV and figure:

   ```powershell
   python -m pip install -r requirements.txt
   python scripts\analyze_priority_inversion.py `
     --input examples\wokwi_priority_inversion\wokwi_serial.log `
     --output-csv examples\wokwi_priority_inversion\summary.csv `
     --plot presentation\images\experiments\02_priority_inheritance.png `
     --timeline-plot presentation\images\experiments\03_priority_inversion_timeline.png
   ```

The capture contains four repetitions per lock type, with the mode order
alternated between repetitions. The parser rejects incomplete captures and
checks the event ordering before producing results.

The checked-in capture records Wokwi ESP32 DevKit v1, Arduino-ESP32 3.3.12,
and ESP-IDF 5.5.5. `summary.csv` retains each repetition's measured blocking
time, lock-hold time, medium-task elapsed time, and framework metadata.
`02_priority_inheritance.png` plots the individual observations and arithmetic
means. `03_priority_inversion_timeline.png` visualizes timestamps from
repetition 0 relative to the high-priority request; the medium-task bar is
elapsed time, not continuous CPU execution. Neither chart uses generated or
randomized measurements. The analyzer checks serial `SUMMARY` values against
timestamps in each `DATA` record.

This is a short observation in Wokwi, not a physical ESP32 benchmark or a
formal bound on blocking. The fixed loop counts and task priorities are
scenario parameters. Simulator and framework versions are emitted in the
serial metadata; record them with any new capture. Do not generalize a measured
wait time to other workloads or FreeRTOS ports.
