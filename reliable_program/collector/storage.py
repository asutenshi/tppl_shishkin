import csv
from dataclasses import dataclass
from pathlib import Path
import threading


@dataclass(frozen=True)
class ServerStats:
    received: int = 0
    valid: int = 0
    saved: int = 0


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
