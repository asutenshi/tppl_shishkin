import csv
from dataclasses import dataclass
import math
import os
from pathlib import Path
import threading

from .config import DEFAULT_IQR_MULTIPLIER


@dataclass(frozen=True)
class ServerStats:
    received: int = 0
    valid: int = 0
    saved: int = 0


@dataclass(frozen=True)
class CleanStats:
    total: int = 0
    removed: int = 0
    kept: int = 0


def _quantile(sorted_vals, q):
    pos = (len(sorted_vals) - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def clean_csv_outliers(path, iqr_multiplier=DEFAULT_IQR_MULTIPLIER):
    csv_path = Path(path)
    with open(csv_path, "r", encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))

    if len(rows) <= 1:
        return CleanStats(0, 0, 0)

    header, data_rows = rows[0], rows[1:]
    num_cols = len(header)

    parsed_rows = []
    for row in data_rows:
        if len(row) != num_cols:
            continue
        try:
            values = [float(cell) for cell in row]
        except ValueError:
            continue
        if all(math.isfinite(v) for v in values):
            parsed_rows.append((row, values))

    if len(parsed_rows) >= 4:
        bounds = []
        for col_idx in range(num_cols):
            col_vals = sorted(values[col_idx] for _, values in parsed_rows)
            q1 = _quantile(col_vals, 0.25)
            q3 = _quantile(col_vals, 0.75)
            iqr = q3 - q1
            bounds.append((q1 - iqr_multiplier * iqr, q3 + iqr_multiplier * iqr))

        kept_rows = [
            row
            for row, values in parsed_rows
            if all(lo <= values[i] <= hi for i, (lo, hi) in enumerate(bounds))
        ]
    else:
        kept_rows = [row for row, _ in parsed_rows]

    tmp_path = csv_path.with_name(f".{csv_path.name}.tmp")
    with open(tmp_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(kept_rows)
        f.flush()
    os.replace(tmp_path, csv_path)

    total = len(data_rows)
    kept = len(kept_rows)
    return CleanStats(total=total, removed=total - kept, kept=kept)


class ServerStorage:

    def __init__(self, spec, output_dir="."):
        self.spec = spec
        self.path = Path(output_dir) / spec.csv_filename
        self._lock = threading.Lock()
        self._seen = set()
        self._received = 0
        self._valid = 0
        self._saved = 0
        self._file = None
        self._writer = None

    def open(self):
        with self._lock:
            if self._file is not None:
                return
            self._file = open(self.path, "w", encoding="utf-8", newline="")
            self._writer = csv.writer(self._file)
            self._writer.writerow(self.spec.csv_headers)
            # сразу сбрасываем буфер Python в ОС, чтобы данные не потерялись при сбое
            self._file.flush()

    def close(self):
        with self._lock:
            if self._file is not None:
                self._file.flush()
                self._file.close()
                self._file = None
                self._writer = None

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, *args):
        self.close()

    def record_invalid(self):
        with self._lock:
            self._received += 1

    def record_valid(self, record):
        with self._lock:
            self._received += 1
            self._valid += 1

            if record in self._seen:
                return False

            self._seen.add(record)
            self._writer.writerow(record)
            self._file.flush()
            self._saved += 1

            return True

    def snapshot_stats(self):
        with self._lock:
            return ServerStats(self._received, self._valid, self._saved)
