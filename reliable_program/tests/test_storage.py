import csv
import threading

from collector.config import SERVER1_SPEC, SERVER2_SPEC
from collector.storage import CleanStats, ServerStats, ServerStorage, clean_csv_outliers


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

    def test_clean_csv_outliers(self, tmp_path):
        # 1. Только заголовок -> ничего не удаляется
        empty_csv = tmp_path / "empty.csv"
        empty_csv.write_text("timestamp_us,temperature,pressure\n", encoding="utf-8")
        assert clean_csv_outliers(empty_csv) == CleanStats(total=0, removed=0, kept=0)

        # 2. Меньше 4 валидных строк: нечисловые/inf удаляются, остальные сохраняются
        small_csv = tmp_path / "small.csv"
        small_csv.write_text(
            "timestamp_us,temperature,pressure\n"
            "1000,20.5,1010\n"
            "2000,inf,-500\n"
            "3000,nan,1012\n"
            "4000,21.0,1011\n",
            encoding="utf-8",
        )
        assert clean_csv_outliers(small_csv) == CleanStats(total=4, removed=2, kept=2)
        assert read_csv_rows(small_csv) == [
            ["timestamp_us", "temperature", "pressure"],
            ["1000", "20.5", "1010"],
            ["4000", "21.0", "1011"],
        ]

        # 3. Чистые данные без выбросов -> IQR не удаляет ни одной валидной строки
        clean_csv = tmp_path / "clean.csv"
        clean_lines = [
            ["timestamp_us", "x", "y", "z"],
            ["1000", "10", "11", "10"],
            ["2000", "15", "16", "14"],
            ["3000", "20", "22", "19"],
            ["4000", "25", "24", "26"],
            ["5000", "30", "31", "29"],
            ["6000", "35", "34", "36"],
        ]
        with open(clean_csv, "w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerows(clean_lines)
        assert clean_csv_outliers(clean_csv) == CleanStats(total=6, removed=0, kept=6)
        assert read_csv_rows(clean_csv) == clean_lines

        # 4. Выбросы (inf, 999.99/-500, сбитый timestamp, битая строка) удаляются, нормальные остаются
        noisy_csv = tmp_path / "noisy.csv"
        with open(noisy_csv, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["timestamp_us", "temperature", "pressure"])
            for i in range(10):
                writer.writerow([1_000_000 + i * 500_000, f"{20.0 + i * 0.5}", 1000 + i])
            writer.writerow([1_002_500, "999.99", -500])  # выброс датчика
            writer.writerow([1_003_000, "inf", -500])  # inf
            writer.writerow([999_999_999_999, "22.0", 1005])  # выброс timestamp
            writer.writerow(["bad", "22.0", 1005])  # нечисловое поле
            writer.writerow([1_003_500, "22.0"])  # неверное число колонок

        assert clean_csv_outliers(noisy_csv) == CleanStats(total=15, removed=5, kept=10)
        result = read_csv_rows(noisy_csv)
        assert len(result) == 11
        assert result[1] == ["1000000", "20.0", "1000"]
