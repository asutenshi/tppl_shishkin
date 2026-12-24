import csv
import threading

from collector.config import SERVER1_SPEC, SERVER2_SPEC
from collector.storage import ServerStats, ServerStorage


def read_csv_rows(path):
    with open(path, "r", encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


class TestServerStorage:
    def test_streaming_dedup_invalid_and_idempotent_lifecycle(self, tmp_path):
        storage = ServerStorage(SERVER1_SPEC, output_dir=tmp_path)
        storage.close()  # повторный/ранний close безопасен

        with storage:
            storage.open()  # повторный open не перезаписывает файл
            assert read_csv_rows(storage.path) == [["timestamp_us", "temperature", "pressure"]]

            assert storage.record_valid((1000, 21.5, 1013)) is True
            assert storage.record_valid((1000, 21.5, 1013)) is False
            assert storage.record_valid((1000, 22.0, 1013)) is True
            assert storage.record_valid((2000, 21.5, 1013)) is True
            storage.record_invalid()

            # Проверяем потоковый flush до закрытия файла
            assert len(read_csv_rows(storage.path)) == 4
            assert storage.snapshot_stats() == ServerStats(received=5, valid=4, saved=3)

    def test_concurrent_writes(self, tmp_path):
        num_threads, per_thread, invalid_each = 4, 100, 25

        with ServerStorage(SERVER2_SPEC, output_dir=tmp_path) as storage:
            barrier = threading.Barrier(num_threads)

            def worker(tid):
                barrier.wait()
                for i in range(per_thread):
                    if i < 50:
                        storage.record_valid((i, i, i * 2, i * 3))
                    else:
                        storage.record_valid((10_000 + tid * 1000 + i, tid, i, -i))
                for _ in range(invalid_each):
                    storage.record_invalid()

            threads = [threading.Thread(target=worker, args=(t,)) for t in range(num_threads)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()

            expected_saved = 50 + num_threads * 50
            assert storage.snapshot_stats() == ServerStats(
                received=num_threads * (per_thread + invalid_each),
                valid=num_threads * per_thread,
                saved=expected_saved,
            )

        rows = read_csv_rows(tmp_path / SERVER2_SPEC.csv_filename)
        assert rows[0] == ["timestamp_us", "x", "y", "z"]
        assert len({tuple(r) for r in rows[1:]}) == expected_saved
