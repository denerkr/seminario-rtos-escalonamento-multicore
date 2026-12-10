#!/usr/bin/env python3
"""Validate and summarize the Wokwi priority-inversion experiment."""

import argparse
import csv
import sys
from dataclasses import dataclass
from pathlib import Path
from statistics import mean
from typing import Dict, List, TextIO


DATA_HEADER = [
    "DATA",
    "mode",
    "repeat",
    "low_lock_us",
    "low_unlock_us",
    "medium_start_us",
    "medium_finish_us",
    "high_attempt_us",
    "high_acquired_us",
    "high_wait_us",
    "low_hold_us",
]
EXPECTED_ORDER = [
    ("mutex", 0),
    ("binary", 0),
    ("binary", 1),
    ("mutex", 1),
    ("mutex", 2),
    ("binary", 2),
    ("binary", 3),
    ("mutex", 3),
]


@dataclass(frozen=True)
class Sample:
    mode: str
    repeat: int
    low_lock_us: int
    low_unlock_us: int
    medium_start_us: int
    medium_finish_us: int
    high_attempt_us: int
    high_acquired_us: int
    high_wait_us: int
    low_hold_us: int

    @property
    def medium_wall_us(self) -> int:
        return self.medium_finish_us - self.medium_start_us


@dataclass(frozen=True)
class Capture:
    platform: str
    arduino_esp32: str
    esp_idf: str
    samples: List[Sample]


def parse_log(stream: TextIO) -> Capture:
    """Parse and validate a complete capture, including redundant summaries."""
    metadata: Dict[str, str] = {}
    samples: Dict[tuple, Sample] = {}
    summaries: Dict[tuple, tuple] = {}
    header_seen = False
    end_seen = False

    for line_number, line in enumerate(stream, start=1):
        fields = next(csv.reader([line.strip()]))
        if not fields:
            continue
        if fields == ["END", "complete"]:
            if end_seen:
                raise ValueError("duplicate END,complete marker")
            end_seen = True
            continue
        if fields[0] == "META":
            if end_seen or len(fields) != 3:
                raise ValueError("line {}: invalid META record".format(line_number))
            if fields[1] in metadata:
                raise ValueError("line {}: duplicate metadata key".format(line_number))
            metadata[fields[1]] = fields[2]
            continue
        if fields[0] == "DATA" and fields == DATA_HEADER:
            if header_seen or end_seen:
                raise ValueError("line {}: duplicate or misplaced DATA header".format(line_number))
            header_seen = True
            continue
        if fields[0] == "DATA":
            if end_seen:
                raise ValueError("line {}: DATA record after completion".format(line_number))
            if not header_seen:
                raise ValueError("DATA record appeared before its header")
            if len(fields) != len(DATA_HEADER):
                raise ValueError("line {}: expected 11 DATA fields".format(line_number))
            try:
                sample = Sample(
                    mode=fields[1],
                    repeat=int(fields[2]),
                    low_lock_us=int(fields[3]),
                    low_unlock_us=int(fields[4]),
                    medium_start_us=int(fields[5]),
                    medium_finish_us=int(fields[6]),
                    high_attempt_us=int(fields[7]),
                    high_acquired_us=int(fields[8]),
                    high_wait_us=int(fields[9]),
                    low_hold_us=int(fields[10]),
                )
            except ValueError as error:
                raise ValueError(
                    "line {}: invalid numeric DATA field".format(line_number)
                ) from error
            key = (sample.mode, sample.repeat)
            if key in samples:
                raise ValueError("line {}: duplicate DATA record".format(line_number))
            if sample.mode not in ("mutex", "binary") or sample.repeat not in range(4):
                raise ValueError("line {}: unexpected mode or repetition".format(line_number))
            if (
                sample.low_unlock_us <= sample.low_lock_us
                or sample.medium_finish_us <= sample.medium_start_us
                or sample.high_acquired_us < sample.high_attempt_us
                or sample.low_lock_us > sample.high_attempt_us
                or sample.high_acquired_us < sample.low_unlock_us
            ):
                raise ValueError("line {}: inconsistent event ordering".format(line_number))
            if sample.high_wait_us != sample.high_acquired_us - sample.high_attempt_us:
                raise ValueError("line {}: high_wait_us does not match timestamps".format(line_number))
            if sample.low_hold_us != sample.low_unlock_us - sample.low_lock_us:
                raise ValueError("line {}: low_hold_us does not match timestamps".format(line_number))
            samples[key] = sample
            continue
        if fields[0] == "SUMMARY":
            if end_seen or len(fields) != 9:
                raise ValueError("line {}: invalid SUMMARY record".format(line_number))
            try:
                key = (fields[1], int(fields[2]))
                values = (int(fields[4]), int(fields[6]), int(fields[8]))
            except ValueError as error:
                raise ValueError(
                    "line {}: invalid numeric SUMMARY field".format(line_number)
                ) from error
            if fields[3] != "high_wait_us" or fields[5] != "low_hold_us":
                raise ValueError("line {}: unexpected SUMMARY fields".format(line_number))
            if fields[7] != "medium_wall_us":
                raise ValueError("line {}: unexpected SUMMARY fields".format(line_number))
            if key in summaries:
                raise ValueError("line {}: duplicate SUMMARY record".format(line_number))
            summaries[key] = values

    if not header_seen:
        raise ValueError("DATA header is missing")
    if not end_seen:
        raise ValueError("END,complete is missing; the simulator run may be incomplete")
    required_metadata = {"platform", "arduino_esp32", "esp_idf"}
    if set(metadata) != required_metadata:
        raise ValueError("required simulator and framework metadata is missing or unexpected")
    if list(samples) != EXPECTED_ORDER:
        raise ValueError("capture must contain all eight repetitions in alternating order")
    if set(summaries) != set(samples):
        raise ValueError("SUMMARY records do not match DATA records")

    ordered_samples = [samples[key] for key in EXPECTED_ORDER]
    for sample in ordered_samples:
        reported = summaries[(sample.mode, sample.repeat)]
        measured = (sample.high_wait_us, sample.low_hold_us, sample.medium_wall_us)
        if reported != measured:
            raise ValueError(
                "SUMMARY values disagree with timestamps for {} repetition {}".format(
                    sample.mode, sample.repeat
                )
            )
    return Capture(
        platform=metadata["platform"],
        arduino_esp32=metadata["arduino_esp32"],
        esp_idf=metadata["esp_idf"],
        samples=ordered_samples,
    )


def write_summary(path: Path, capture: Capture) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "mode",
        "repeat",
        "high_wait_us",
        "low_hold_us",
        "medium_wall_us",
        "platform",
        "arduino_esp32",
        "esp_idf",
    ]
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        for sample in capture.samples:
            writer.writerow(
                {
                    "mode": sample.mode,
                    "repeat": sample.repeat,
                    "high_wait_us": sample.high_wait_us,
                    "low_hold_us": sample.low_hold_us,
                    "medium_wall_us": sample.medium_wall_us,
                    "platform": capture.platform,
                    "arduino_esp32": capture.arduino_esp32,
                    "esp_idf": capture.esp_idf,
                }
            )


def write_plot(path: Path, capture: Capture) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    path.parent.mkdir(parents=True, exist_ok=True)
    metrics = [
        ("high_wait_us", "Espera da tarefa alta"),
        ("low_hold_us", "Lock da tarefa baixa"),
        ("medium_wall_us", "Tempo da tarefa média"),
    ]
    modes = [
        ("mutex", "#2463a6"),
        ("binary", "#d56b35"),
    ]
    offsets = (-0.12, -0.04, 0.04, 0.12)
    figure, axes = plt.subplots(1, 3, figsize=(12, 4.8))

    for axis, (metric, title) in zip(axes, metrics):
        for position, (mode, color) in enumerate(modes):
            selected = [sample for sample in capture.samples if sample.mode == mode]
            values = [getattr(sample, metric) / 1000 for sample in selected]
            average = mean(values)
            axis.bar(position, average, width=0.56, color=color, alpha=0.22, zorder=1)
            axis.scatter(
                [position + offset for offset in offsets],
                values,
                color=color,
                edgecolor="white",
                linewidth=0.6,
                s=42,
                zorder=3,
            )
            axis.annotate(
                "{:.1f}".format(average),
                (position, average),
                xytext=(0, 7),
                textcoords="offset points",
                ha="center",
                fontsize=8,
            )
        axis.set_title(title, fontsize=11, weight="bold")
        axis.set_xticks([0, 1], ["Mutex", "Sem. binário"], fontsize=9)
        axis.set_ylabel("Milissegundos", fontsize=9)
        axis.tick_params(axis="y", labelsize=9)
        axis.grid(axis="y", alpha=0.22, zorder=0)
        axis.spines[["top", "right"]].set_visible(False)

    figure.suptitle(
        "Quatro repetições com carga fixa por método de sincronização",
        fontsize=11,
        weight="bold",
        y=0.98,
    )
    figure.text(
        0.5,
        0.01,
        "{} | Arduino-ESP32 {} | ESP-IDF {}".format(
            capture.platform, capture.arduino_esp32, capture.esp_idf
        ),
        ha="center",
        fontsize=8,
        color="#555555",
    )
    figure.tight_layout(rect=(0.03, 0.07, 0.98, 0.92))
    figure.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(figure)


def write_timeline_plot(path: Path, capture: Capture) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    path.parent.mkdir(parents=True, exist_ok=True)
    representative = {
        sample.mode: sample for sample in capture.samples if sample.repeat == 0
    }
    colors = {
        "owner": "#087e8b",
        "blocked": "#d5683b",
        "medium": "#2463a6",
    }
    intervals = (
        ("Tarefa baixa: lock", "low_lock_us", "low_unlock_us", colors["owner"]),
        ("Tarefa alta: espera", "high_attempt_us", "high_acquired_us", colors["blocked"]),
        ("Tarefa média: decorrido", "medium_start_us", "medium_finish_us", colors["medium"]),
    )
    relative_bounds = []
    for sample in representative.values():
        origin = sample.high_attempt_us
        relative_bounds.extend(
            (
                getattr(sample, start) - origin,
                getattr(sample, end) - origin,
            )
            for _, start, end, _ in intervals
        )
    x_min = min(start for start, _ in relative_bounds) / 1000 - 5
    x_max = max(end for _, end in relative_bounds) / 1000 + 5

    figure, axes = plt.subplots(2, 1, figsize=(10, 5.4), sharex=True)
    for axis, mode, title in zip(
        axes,
        ("mutex", "binary"),
        ("Mutex", "Semáforo binário"),
    ):
        sample = representative[mode]
        origin = sample.high_attempt_us
        for y, (label, start, end, color) in enumerate(intervals):
            start_ms = (getattr(sample, start) - origin) / 1000
            end_ms = (getattr(sample, end) - origin) / 1000
            axis.broken_barh(
                [(start_ms, end_ms - start_ms)],
                (2 - y - 0.28, 0.56),
                facecolors=color,
            )
        axis.axvline(0, color="#263746", linestyle="--", linewidth=1)
        axis.set_title("{} | repetição 0".format(title), loc="left", fontsize=10)
        axis.set_yticks(
            [0, 1, 2],
            ["Tarefa média", "Tarefa alta", "Tarefa baixa"],
            fontsize=9,
        )
        axis.grid(axis="x", alpha=0.22)
        axis.set_xlim(x_min, x_max)
        axis.spines[["top", "right", "left"]].set_visible(False)
        axis.tick_params(axis="y", length=0)

    axes[-1].set_xlabel("Tempo relativo ao pedido da tarefa alta (ms)")
    axes[0].set_ylabel("Intervalo observado")
    axes[1].set_ylabel("Intervalo observado")
    figure.suptitle("Intervalos temporais medidos em uma repetição", weight="bold")
    figure.text(
        0.5,
        0.01,
        "t=0 marca o pedido da tarefa alta. A faixa da tarefa média é tempo decorrido, "
        "não execução contínua de CPU.",
        ha="center",
        fontsize=8,
        color="#555555",
    )
    figure.legend(
        handles=[
            Patch(facecolor=colors["owner"], label="Lock retido pela tarefa baixa"),
            Patch(facecolor=colors["blocked"], label="Espera da tarefa alta"),
            Patch(facecolor=colors["medium"], label="Intervalo decorrido da tarefa média"),
        ],
        loc="lower center",
        ncol=3,
        bbox_to_anchor=(0.5, 0.035),
        frameon=False,
        fontsize=8,
    )
    figure.tight_layout(rect=(0.02, 0.13, 0.98, 0.93))
    figure.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(figure)


def main(argv: List[str] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="complete Wokwi serial log")
    parser.add_argument("--output-csv", type=Path, required=True, help="validated records CSV path")
    parser.add_argument("--plot", type=Path, required=True, help="PNG chart path")
    parser.add_argument(
        "--timeline-plot",
        type=Path,
        required=True,
        help="PNG observed-interval timeline path",
    )
    args = parser.parse_args(argv)

    try:
        with args.input.open("r", encoding="utf-8") as source:
            capture = parse_log(source)
        write_summary(args.output_csv, capture)
        write_plot(args.plot, capture)
        write_timeline_plot(args.timeline_plot, capture)
    except (OSError, ValueError, ImportError) as error:
        print("Error: {}".format(error), file=sys.stderr)
        return 2

    print("Validated {} complete scenarios.".format(len(capture.samples)))
    print("Summary written to {}".format(args.output_csv))
    print("Chart written to {}".format(args.plot))
    print("Timeline written to {}".format(args.timeline_plot))
    return 0


if __name__ == "__main__":
    sys.exit(main())
