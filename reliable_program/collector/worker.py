import socket
import time

from .config import (
    DEFAULT_BACKOFF_INITIAL,
    DEFAULT_BACKOFF_MAX,
    DEFAULT_CONNECT_TIMEOUT,
    DEFAULT_IO_TIMEOUT,
    GET_COMMAND,
)
from .protocol import ProtocolError, handshake, parse_packet, recv_exact


# Если подряд пришло столько битых пакетов, вероятно сбились границы TCP-потока —
# лучше переподключиться, чтобы заново синхронизироваться.
MAX_CONSECUTIVE_INVALID = 3


class ConnectionWorker:

    def __init__(
        self,
        host,
        spec,
        storage,
        deadline,
        stop_event,
        connect_timeout=DEFAULT_CONNECT_TIMEOUT,
        io_timeout=DEFAULT_IO_TIMEOUT,
        backoff_initial=DEFAULT_BACKOFF_INITIAL,
        backoff_max=DEFAULT_BACKOFF_MAX,
    ):
        self.host = host
        self.spec = spec
        self.storage = storage
        self.deadline = deadline
        self.stop_event = stop_event
        self.connect_timeout = connect_timeout
        self.io_timeout = io_timeout
        self.backoff_initial = backoff_initial
        self.backoff_max = backoff_max

    def _remaining_time(self):
        return max(0.0, self.deadline - time.monotonic())

    def _should_stop(self):
        return self.stop_event.is_set() or self._remaining_time() <= 0

    def _effective_timeout(self, base_timeout):
        # Ограничиваем таймаут оставшимся временем сбора, чтобы воркер не висел после дедлайна
        return min(base_timeout, self._remaining_time())

    def _sleep_backoff(self, delay):
        wait = min(delay, self._remaining_time())
        if wait > 0:
            # Event.wait вместо time.sleep: при Ctrl+C воркер проснётся мгновенно
            self.stop_event.wait(timeout=wait)

    def _connect(self, timeout):
        sock = socket.create_connection((self.host, self.spec.port), timeout=timeout)
        try:
            # Отключаем алгоритм Нейгла (TCP_NODELAY), чтобы короткие запросы b"get"
            # уходили сразу, без задержки буферизации
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        return sock

    @staticmethod
    def _close_quietly(sock):
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    def _poll_session(self, sock):
        timeout = self._effective_timeout(self.io_timeout)

        if timeout <= 0:
            return False

        sock.settimeout(timeout)
        handshake(sock)

        got_valid = False
        bad_streak = 0

        while not self._should_stop():
            timeout = self._effective_timeout(self.io_timeout)

            if timeout <= 0:
                break
            sock.settimeout(timeout)
            sock.sendall(GET_COMMAND)

            raw = recv_exact(sock, self.spec.packet_size)
            if len(raw) == 0:
                break

            if len(raw) < self.spec.packet_size:
                self.storage.record_invalid()
                break

            record = parse_packet(raw, self.spec)

            if record is None:
                self.storage.record_invalid()
                bad_streak += 1

                if bad_streak >= MAX_CONSECUTIVE_INVALID:
                    break

                continue

            self.storage.record_valid(record)

            got_valid = True
            bad_streak = 0

        return got_valid

    def run(self):
        backoff = self.backoff_initial

        while not self._should_stop():
            timeout = self._effective_timeout(self.connect_timeout)

            if timeout <= 0:
                break

            sock = None
            got_valid = False

            try:
                sock = self._connect(timeout)
                got_valid = self._poll_session(sock)
            except (OSError, ProtocolError):
                pass
            finally:
                self._close_quietly(sock)

            if self._should_stop():
                break

            if got_valid:
                backoff = self.backoff_initial
            else:
                self._sleep_backoff(backoff)
                backoff = min(backoff * 2, self.backoff_max)
