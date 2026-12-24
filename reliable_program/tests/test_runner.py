import csv
import socket
import threading
import time
import pytest

from collector.config import AUTH_KEY, AUTH_RESPONSE, GET_COMMAND, ServerSpec
from collector.runner import collect, format_summary
from collector.storage import ServerStats
from tests.test_worker import FakeSensorServer, make_packet, server_recv_exact


def read_csv(path):
    with open(path, "r", encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


class TestRunner:
    def test_format_summary_and_validation(self, tmp_path):
        stats = {
            "server1": ServerStats(received=100, valid=95, saved=80),
            "server2": ServerStats(received=50, valid=50, saved=42),
        }
        assert format_summary(stats) == (
            "server1: received=100, valid=95, saved=80\n"
            "server2: received=50, valid=50, saved=42"
        )

        for kwargs in (
            {"host": ""},
            {"host": "127.0.0.1", "duration": -1},
            {"host": "127.0.0.1", "connections_per_server": 0},
            {"host": "127.0.0.1", "connections_per_server": 5},
        ):
            with pytest.raises(ValueError):
                collect(output_dir=tmp_path, **kwargs)

    def test_parallel_collection_and_dead_server_isolation(self, tmp_path):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.bind(("127.0.0.1", 0))
        dead_port = s.getsockname()[1]
        s.close()

        seq = 0
        lock = threading.Lock()
        spec_holder = []

        def healthy_handler(conn, conn_id):
            nonlocal seq
            if server_recv_exact(conn, len(AUTH_KEY)) != AUTH_KEY:
                return
            conn.sendall(AUTH_RESPONSE)
            spec = spec_holder[0]
            while True:
                if server_recv_exact(conn, len(GET_COMMAND)) != GET_COMMAND:
                    return
                with lock:
                    seq += 1
                    idx = seq
                time.sleep(0.01)
                conn.sendall(make_packet(spec, 5000 + idx, idx, -idx, idx * 2))

        with FakeSensorServer(healthy_handler) as srv2:
            spec1 = ServerSpec("server1", dead_port, ">fh", "temp_pressure.csv", ("timestamp_us", "temperature", "pressure"))
            spec2 = ServerSpec("server2", srv2.port, ">iii", "accel.csv", ("timestamp_us", "x", "y", "z"))
            spec_holder.append(spec2)

            stats = collect(
                host="127.0.0.1",
                duration=0.2,
                servers=(spec1, spec2),
                connections_per_server=3,
                output_dir=tmp_path,
                connect_timeout=0.1,
                io_timeout=0.2,
            )
            assert srv2.connection_count == 3

        assert stats["server1"] == ServerStats(0, 0, 0)
        assert stats["server2"].saved > 0
        assert read_csv(tmp_path / "temp_pressure.csv") == [["timestamp_us", "temperature", "pressure"]]
        assert len(read_csv(tmp_path / "accel.csv")) - 1 == stats["server2"].saved

    def test_keyboard_interrupt_sets_stop_event(self, tmp_path, monkeypatch):
        stop = threading.Event()
        real_join = threading.Thread.join
        raised = False

        def interrupting_join(self, timeout=None):
            nonlocal raised
            if timeout is not None and not raised:
                raised = True
                raise KeyboardInterrupt
            return real_join(self, timeout=timeout)

        monkeypatch.setattr(threading.Thread, "join", interrupting_join)

        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.bind(("127.0.0.1", 0))
        unused_port = s.getsockname()[1]
        s.close()

        spec = ServerSpec("server1", unused_port, ">fh", "temp_pressure.csv", ("timestamp_us", "temperature", "pressure"))
        stats = collect(
            host="127.0.0.1",
            duration=5.0,
            servers=(spec,),
            connections_per_server=1,
            output_dir=tmp_path,
            connect_timeout=0.05,
            stop_event=stop,
        )
        assert stop.is_set() is True
        assert stats["server1"] == ServerStats(0, 0, 0)
