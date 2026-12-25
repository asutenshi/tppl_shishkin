import os
import select
import termios
import time
import tty

from .errors import DeviceError
from .interpreter import DEVICE_LED_COUNT, ExecutionBackend, build_frame


DEFAULT_BAUDRATE = 115200
DEFAULT_STARTUP_WAIT = 5.0
DEFAULT_TIMEOUT = 2.0

BAUD_MAP = {
    9600: termios.B9600,
    19200: termios.B19200,
    38400: termios.B38400,
    57600: termios.B57600,
    115200: termios.B115200,
}


class DeviceBackend(ExecutionBackend):

    def __init__(
        self,
        port,
        baudrate=DEFAULT_BAUDRATE,
        timeout=DEFAULT_TIMEOUT,
        startup_wait=DEFAULT_STARTUP_WAIT,
        led_count=DEVICE_LED_COUNT,
    ):
        if led_count <= 0:
            raise DeviceError("device LED count must be positive")
        if baudrate not in BAUD_MAP:
            raise DeviceError(f"unsupported baudrate: {baudrate}")
        if startup_wait < 0:
            raise DeviceError("startup wait must be non-negative")
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.startup_wait = startup_wait
        self.led_count = led_count
        self._fd = None
        self.frames = []

    def _configure_port(self):
        # переводим порт в raw-режим и задаем параметры 8N1 и скорость
        tty.setraw(self._fd, termios.TCSANOW)
        attrs = termios.tcgetattr(self._fd)
        attrs[0] |= termios.IGNBRK
        attrs[2] |= termios.CS8 | termios.CREAD | termios.CLOCAL
        attrs[2] &= ~(termios.PARENB | termios.CSTOPB | termios.CRTSCTS)
        baud = BAUD_MAP[self.baudrate]
        attrs[4] = baud
        attrs[5] = baud
        termios.tcsetattr(self._fd, termios.TCSANOW, attrs)

    def _wait_ready(self):
        # ждем стартовое сообщение READY от устройства (игнорируем стартовый вывод до него)
        deadline = time.monotonic() + self.startup_wait

        while True:
            line = self._read_line(deadline - time.monotonic())
            if line is None:
                raise DeviceError("device timeout waiting for READY")
            if line.lstrip("\x00\ufffd").strip() == "READY":
                return

    def open(self):
        if self._fd is not None:
            return

        try:
            self._fd = os.open(self.port, os.O_RDWR | os.O_NOCTTY)
            self._configure_port()
        except (OSError, termios.error) as e:
            self.close()
            raise DeviceError(f"cannot open device '{self.port}': {e}") from e

        try:
            self._wait_ready()
        except DeviceError:
            self.close()
            raise

    def close(self):
        if self._fd is not None:
            fd = self._fd
            self._fd = None
            os.close(fd)

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, *args):
        self.close()

    def _read_line(self, timeout):
        if self._fd is None:
            raise DeviceError("device is not open")

        deadline = time.monotonic() + timeout
        buf = bytearray()

        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None

            readable, _, _ = select.select([self._fd], [], [], remaining)
            if not readable:
                return None

            try:
                chunk = os.read(self._fd, 1)
            except OSError as e:
                raise DeviceError(f"device read error: {e}") from e

            if not chunk:
                return None

            if chunk == b"\n":
                return buf.decode("utf-8", errors="replace").rstrip("\r")

            buf.extend(chunk)

    def _send_frame(self, frame):
        if self._fd is None:
            raise DeviceError("device is not open")

        payload = (frame + "\n").encode("ascii")
        written = 0

        try:
            while written < len(payload):
                written += os.write(self._fd, payload[written:])
        except OSError as e:
            raise DeviceError(f"device write error: {e}") from e

        response = self._read_line(self.timeout)
        if response is None:
            raise DeviceError(f"device timeout waiting for response to frame '{frame}'")
        if response == "ERR":
            raise DeviceError(f"device rejected frame '{frame}' with ERR")
        if response != "OK":
            raise DeviceError(f"unexpected device response '{response}'")

    def on_state(self, time_ms, leds, targets):
        if len(leds) > self.led_count:
            raise DeviceError(
                f"device supports at most {self.led_count} LEDs, got {len(leds)}"
            )

        frame = build_frame(leds, self.led_count)
        self._send_frame(frame)
        self.frames.append(frame)

    def on_wait(self, duration_ms):
        if duration_ms > 0:
            time.sleep(duration_ms / 1000.0)



