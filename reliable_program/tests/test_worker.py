import socket
import struct
import threading
import time

from collector.config import AUTH_KEY, AUTH_RESPONSE, GET_COMMAND, ServerSpec
from collector.storage import ServerStorage
from collector.worker import ConnectionWorker


def make_packet(spec, *values, corrupt_checksum=False):
    body = struct.pack(spec.struct_format, *values)
    checksum = (sum(body) + int(corrupt_checksum)) % 256
    return body + bytes([checksum])


def make_spec(port):
    return ServerSpec(
        name="server1",
        port=port,
        payload_format=">fh",
        csv_filename="temp_pressure.csv",
        csv_headers=("timestamp_us", "temperature", "pressure"),
    )


def server_recv_exact(conn, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            break
        buf.extend(chunk)
    return bytes(buf)


class FakeSensorServer:
    def __init__(self, handler):
        self._handler = handler
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("127.0.0.1", 0))
        self._sock.listen(16)
        self._sock.settimeout(0.05)
        self.port = self._sock.getsockname()[1]
        self.connection_count = 0
        self._stop = threading.Event()
        self._threads = []
        self._accept_thread = threading.Thread(target=self._accept_loop, daemon=True)

    def _accept_loop(self):
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            self.connection_count += 1
            t = threading.Thread(
                target=self._run_client, args=(conn, self.connection_count), daemon=True
            )
            self._threads.append(t)
            t.start()

    def _run_client(self, conn, conn_id):
        try:
            conn.settimeout(2.0)
            self._handler(conn, conn_id)
        except OSError:
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def __enter__(self):
        self._accept_thread.start()
        return self

    def __exit__(self, *args):
        self._stop.set()
        try:
            self._sock.close()
        except OSError:
            pass
        self._accept_thread.join(timeout=2.0)
        for t in self._threads:
            t.join(timeout=1.0)


class TestConnectionWorker:
    def test_fragmented_dedup_invalid_reconnect_and_clean_eof(self, tmp_path):
        stop = threading.Event()
        spec_holder = []

        def handler(conn, conn_id):
            if server_recv_exact(conn, len(AUTH_KEY)) != AUTH_KEY:
                return
            conn.sendall(b"gra")
            conn.sendall(b"nted")
            spec = spec_holder[0]

            if conn_id == 1:
                packets = [
                    make_packet(spec, 1001, 20.5, 1000),
                    make_packet(spec, 1001, 20.5, 1000),  # дубликат
                    make_packet(spec, 1002, 21.0, 1001, corrupt_checksum=True),
                ]
                for pkt in packets:
                    assert server_recv_exact(conn, len(GET_COMMAND)) == GET_COMMAND
                    for i in range(0, len(pkt), 4):
                        conn.sendall(pkt[i : i + 4])
                return

            if conn_id == 2:
                assert server_recv_exact(conn, len(GET_COMMAND)) == GET_COMMAND
                conn.sendall(make_packet(spec, 1003, 22.0, 1002))
                # Штатное закрытие соединения (0 байт в ответ на get)
                server_recv_exact(conn, len(GET_COMMAND))
                return

            assert server_recv_exact(conn, len(GET_COMMAND)) == GET_COMMAND
            conn.sendall(make_packet(spec, 1004, 23.0, 1003))
            stop.set()

        with FakeSensorServer(handler) as srv:
            spec = make_spec(srv.port)
            spec_holder.append(spec)
            with ServerStorage(spec, output_dir=tmp_path) as storage:
                ConnectionWorker(
                    host="127.0.0.1",
                    spec=spec,
                    storage=storage,
                    deadline=time.monotonic() + 3.0,
                    stop_event=stop,
                    backoff_initial=0.02,
                ).run()
                stats = storage.snapshot_stats()
                assert (stats.received, stats.valid, stats.saved) == (5, 4, 3)
                assert srv.connection_count == 3

    def test_recovery_from_handshake_timeout_desync_and_truncation(self, tmp_path):
        stop = threading.Event()
        spec_holder = []

        def handler(conn, conn_id):
            if server_recv_exact(conn, len(AUTH_KEY)) != AUTH_KEY:
                return
            if conn_id == 1:
                conn.sendall(b"denied!")  # ошибка handshake
                return
            conn.sendall(AUTH_RESPONSE)
            spec = spec_holder[0]
            if conn_id == 2:
                server_recv_exact(conn, len(GET_COMMAND))
                time.sleep(0.3)  # таймаут
                return
            if conn_id == 3:
                # Битый пакет -> немедленное переподключение, не копим серию битых пакетов
                for i in range(5):
                    if server_recv_exact(conn, len(GET_COMMAND)) != GET_COMMAND:
                        return
                    conn.sendall(make_packet(spec, 1000 + i, 20.0, 1000, corrupt_checksum=True))
                return
            if conn_id == 4:
                # Обрыв на половине пакета
                assert server_recv_exact(conn, len(GET_COMMAND)) == GET_COMMAND
                conn.sendall(make_packet(spec, 2000, 21.0, 1001)[:6])
                return

            assert server_recv_exact(conn, len(GET_COMMAND)) == GET_COMMAND
            conn.sendall(make_packet(spec, 3000, 25.0, 1010))
            stop.set()

        with FakeSensorServer(handler) as srv:
            spec = make_spec(srv.port)
            spec_holder.append(spec)
            with ServerStorage(spec, output_dir=tmp_path) as storage:
                ConnectionWorker(
                    host="127.0.0.1",
                    spec=spec,
                    storage=storage,
                    deadline=time.monotonic() + 3.0,
                    stop_event=stop,
                    io_timeout=0.1,
                    backoff_initial=0.01,
                    backoff_max=0.03,
                ).run()
                stats = storage.snapshot_stats()
                assert (stats.received, stats.valid, stats.saved) == (3, 1, 1)
                assert srv.connection_count == 5

    def test_timeout_after_valid_packet_resets_backoff_without_sleep(self, tmp_path):
        stop = threading.Event()
        spec_holder = []

        def handler(conn, conn_id):
            if server_recv_exact(conn, len(AUTH_KEY)) != AUTH_KEY:
                return
            if conn_id in (1, 3):
                conn.sendall(b"denied!")  # сбой handshake -> backoff
                return
            conn.sendall(AUTH_RESPONSE)
            spec = spec_holder[0]
            if conn_id == 2:
                assert server_recv_exact(conn, len(GET_COMMAND)) == GET_COMMAND
                conn.sendall(make_packet(spec, 1001, 20.5, 1000))
                assert server_recv_exact(conn, len(GET_COMMAND)) == GET_COMMAND
                time.sleep(0.3)  # таймаут уже после валидного пакета
                return

            assert server_recv_exact(conn, len(GET_COMMAND)) == GET_COMMAND
            conn.sendall(make_packet(spec, 1002, 21.0, 1001))
            stop.set()

        with FakeSensorServer(handler) as srv:
            spec = make_spec(srv.port)
            spec_holder.append(spec)
            with ServerStorage(spec, output_dir=tmp_path) as storage:
                worker = ConnectionWorker(
                    host="127.0.0.1",
                    spec=spec,
                    storage=storage,
                    deadline=time.monotonic() + 3.0,
                    stop_event=stop,
                    io_timeout=0.08,
                    backoff_initial=0.05,
                    backoff_max=0.2,
                )
                sleep_delays = []
                worker._sleep_backoff = sleep_delays.append
                worker.run()

                stats = storage.snapshot_stats()
                assert (stats.received, stats.valid, stats.saved) == (2, 2, 2)
                assert srv.connection_count == 4
                # conn 1 -> sleep 0.05; conn 2 (валидный пакет + таймаут) -> без сна и сброс backoff;
                # conn 3 -> снова sleep 0.05 (не 0.10 и не 0.20)
                assert sleep_delays == [0.05, 0.05]

    def test_unreachable_and_defensive_branches(self, tmp_path, monkeypatch):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.bind(("127.0.0.1", 0))
        unused_port = s.getsockname()[1]
        s.close()

        spec = make_spec(unused_port)
        stop = threading.Event()
        with ServerStorage(spec, output_dir=tmp_path) as storage:
            # Недоступный порт: не падает, выходит по дедлайну
            worker = ConnectionWorker(
                host="127.0.0.1",
                spec=spec,
                storage=storage,
                deadline=time.monotonic() + 0.15,
                stop_event=stop,
                connect_timeout=0.05,
                backoff_initial=0.02,
                backoff_max=0.05,
            )
            worker.run()
            assert storage.snapshot_stats().received == 0

            # Просроченный дедлайн: _sleep_backoff и _poll_session сразу выходят
            expired = ConnectionWorker("127.0.0.1", spec, storage, time.monotonic() - 1.0, stop)
            expired._sleep_backoff(1.0)
            assert expired._poll_session(None) is False

            # _close_quietly устойчив к None и OSError; _connect устойчив к OSError на setsockopt
            class BrokenSock:
                def setsockopt(self, *args):
                    raise OSError("no nodelay")

                def settimeout(self, t):
                    pass

                def sendall(self, data):
                    pass

                def recv(self, n):
                    return AUTH_RESPONSE[:n]

                def close(self):
                    raise OSError("close failed")

            ConnectionWorker._close_quietly(None)
            ConnectionWorker._close_quietly(BrokenSock())
            monkeypatch.setattr(socket, "create_connection", lambda addr, timeout=None: BrokenSock())
            assert isinstance(worker._connect(1.0), BrokenSock)

            # Истечение таймаута прямо внутри цикла _poll_session и цикла run
            w2 = ConnectionWorker("127.0.0.1", spec, storage, time.monotonic() + 5.0, stop)
            timeouts = iter([1.0, 0.0])
            monkeypatch.setattr(w2, "_effective_timeout", lambda base: next(timeouts))
            assert w2._poll_session(BrokenSock()) is False

            monkeypatch.setattr(w2, "_effective_timeout", lambda base: 0.0)
            w2.run()
