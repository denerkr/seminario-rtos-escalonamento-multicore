#!/usr/bin/env python3
"""Analyze timing records captured from the Wokwi FreeRTOS experiment."""

import argparse
import csv
import math
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from statistics import mean, stdev
from typing import Dict, Iterable, List, TextIO


TASKS = {"control", "sensor", "comms"}
PLACEMENTS = {"unpinned", "pinned"}
REPEATS = 2
SAMPLES_PER_TASK = 12
DATA_HEADER = [
    "DATA",
    "placement",
    "repeat",
    "task",
    "sequence",
    "period_ticks",
    "release_tick",
    "start_tick",
    "finish_tick",
    "start_us",
    "finish_us",
    "core",
]


@dataclass(frozen=True)
class Sample:
    placement: str
    repeat: int
    task: str
    sequence: int
    period_ticks: int
    release_tick: int
    start_tick: int
    finish_tick: int
    start_us: int
    finish_us: int
    core: int


def parse_log(stream: TextIO) -> List[Sample]:
    """Read and validate the structured records in a Wokwi serial log."""
    samples = []
    header_seen = False
    end_seen = False

    for line_number, line in enumerate(stream, start=1):
        fields = next(csv.reader([line.strip()]))
        if not fields or fields[0] != "DATA":
            if fields == ["END", "complete"]:
                end_seen = True
            continue
        if fields == DATA_HEADER:
            if header_seen:
                raise ValueError("duplicate DATA header")
            header_seen = True
            continue
        if not header_seen:
            raise ValueError("DATA record appeared before its header")
        if len(fields) != len(DATA_HEADER):
            raise ValueError("line {}: expected 12 DATA fields".format(line_number))

        try:
            sample = Sample(
                placement=fields[1],
                repeat=int(fields[2]),
                task=fields[3],
                sequence=int(fields[4]),
                period_ticks=int(fields[5]),
                release_tick=int(fields[6]),
                start_tick=int(fields[7]),
                finish_tick=int(fields[8]),
                start_us=int(fields[9]),
                finish_us=int(fields[10]),
                core=int(fields[11]),
            )
        except ValueError as error:
            raise ValueError(
                "line {}: invalid numeric DATA field".format(line_number)
            ) from error

        if sample.placement not in PLACEMENTS:
            raise ValueError("line {}: unknown placement".format(line_number))
        if sample.task not in TASKS:
            raise ValueError("line {}: unknown task".format(line_number))
        if sample.repeat < 0 or sample.sequence < 0 or sample.period_ticks <= 0:
            raise ValueError("line {}: repeat and sequence must be non-negative".format(line_number))
        if sample.core not in (0, 1):
            raise ValueError("line {}: core must be 0 or 1".format(line_number))
        if (
            sample.start_tick < sample.release_tick
            or sample.finish_tick < sample.start_tick
            or sample.finish_us < sample.start_us
        ):
            raise ValueError("line {}: timestamps precede their event".format(line_number))
        samples.append(sample)

    if not header_seen:
        raise ValueError("DATA header is missing")
    if not end_seen:
        raise ValueError("END,complete is missing; the simulator run may be incomplete")
    return samples


def summarize(
    samples: Iterable[Sample],
    repetitions: int = REPEATS,
    samples_per_task: int = SAMPLES_PER_TASK,
) -> List[Dict[str, object]]:
    """Calculate descriptive timing metrics after requiring a complete run."""
    grouped = defaultdict(list)
    for sample in samples:
        grouped[(sample.placement, sample.repeat, sample.task)].append(sample)

    expected_groups = {
        (placement, repeat, task)
        for placement in PLACEMENTS
        for repeat in range(repetitions)
        for task in TASKS
    }
    if set(grouped) != expected_groups:
        missing = sorted(expected_groups - set(grouped))
        unexpected = sorted(set(grouped) - expected_groups)
        raise ValueError(
            "incomplete or unexpected groups; missing={}, unexpected={}".format(
                missing, unexpected
            )
        )

    for group, records in grouped.items():
        records.sort(key=lambda item: item.sequence)
        sequences = [record.sequence for record in records]
        if sequences != list(range(samples_per_task)):
            raise ValueError("incomplete or duplicate samples in {}".format(group))

    summaries = []
    for placement in sorted(PLACEMENTS):
        for task in sorted(TASKS):
            records = [
                record
                for repeat in range(repetitions)
                for record in grouped[(placement, repeat, task)]
            ]
            period_ticks = records[0].period_ticks
            if any(record.period_ticks != period_ticks for record in records):
                raise ValueError("inconsistent period_ticks for {}".format(task))
            interval_errors = []
            for repeat in range(repetitions):
                run_records = grouped[(placement, repeat, task)]
                interval_errors.extend(
                    (current.start_tick - previous.start_tick) - period_ticks
                    for previous, current in zip(run_records, run_records[1:])
                )

            elapsed_times = [
                record.finish_us - record.start_us for record in records
            ]
            summaries.append(
                {
                    "placement": placement,
                    "task": task,
                    "samples": len(records),
                    "mean_start_lateness_ticks": round(
                        mean(record.start_tick - record.release_tick for record in records), 2
                    ),
                    "period_error_sd_ticks": round(stdev(interval_errors), 2)
                    if len(interval_errors) > 1
                    else 0.0,
                    "mean_abs_period_error_ticks": round(
                        mean(abs(value) for value in interval_errors), 2
                    )
                    if interval_errors
                    else 0.0,
                    "p95_elapsed_us": sorted(elapsed_times)[
                        math.ceil(0.95 * len(elapsed_times)) - 1
                    ],
                    "max_elapsed_us": max(elapsed_times),
                    "deadline_misses": sum(
                        record.finish_tick > record.release_tick + period_ticks
                        for record in records
                    ),
                    "cores_observed": "|".join(
                        str(core) for core in sorted({record.core for record in records})
                    ),
                }
            )
    return summaries


def write_summary(path: Path, summaries: List[Dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=list(summaries[0].keys()))
        writer.writeheader()
        writer.writerows(summaries)


def write_plot(path: Path, summaries: List[Dict[str, object]]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    path.parent.mkdir(parents=True, exist_ok=True)
    tasks = sorted(TASKS)
    placements = ["unpinned", "pinned"]
    colors = {"unpinned": "#d95f5f", "pinned": "#388e62"}
    figure, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    width = 0.36
    x_positions = np.arange(len(tasks))

    for offset, placement in enumerate(placements):
        selected = {
            entry["task"]: entry for entry in summaries if entry["placement"] == placement
        }
        positions = x_positions + (offset - 0.5) * width
        axes[0].bar(
            positions,
            [selected[task]["period_error_sd_ticks"] for task in tasks],
            width,
            label=placement,
            color=colors[placement],
        )
        axes[1].bar(
            positions,
            [selected[task]["p95_elapsed_us"] for task in tasks],
            width,
            label=placement,
            color=colors[placement],
        )

    axes[0].set_title("Erro do intervalo de início (DP)")
    axes[0].set_ylabel("Ticks do FreeRTOS")
    axes[1].set_title("Tempo decorrido entre início e fim (P95)")
    axes[1].set_ylabel("Microssegundos")
    for axis in axes:
        axis.set_xticks(x_positions)
        axis.set_xticklabels(tasks)
        axis.grid(axis="y", alpha=0.25)
        axis.legend(title="Afinidade")
    figure.suptitle("Wokwi ESP32: observações descritivas no simulador")
    figure.tight_layout()
    figure.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(figure)


def main(argv: List[str] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Wokwi serial log")
    parser.add_argument("--output-csv", type=Path, required=True, help="summary CSV path")
    parser.add_argument("--plot", type=Path, help="optional PNG chart path")
    args = parser.parse_args(argv)

    try:
        with args.input.open("r", encoding="utf-8") as source:
            samples = parse_log(source)
        summaries = summarize(samples)
        write_summary(args.output_csv, summaries)
        if args.plot:
            write_plot(args.plot, summaries)
    except (OSError, ValueError, ImportError) as error:
        print("Error: {}".format(error), file=sys.stderr)
        return 2

    print("Validated {} timing records.".format(len(samples)))
    print("Summary written to {}".format(args.output_csv))
    if args.plot:
        print("Chart written to {}".format(args.plot))
    return 0


if __name__ == "__main__":
    sys.exit(main())
