import os
import select
import termios
import time
import tty

import pytest

from interpreter.device import DeviceBackend
from interpreter.errors import DeviceError
from interpreter.interpreter import Interpreter
from interpreter.led import Led


def mock_device(monkeypatch, reply=b"OK\n", initial=b""):
    sent = []
    rx = bytearray(initial)
    state = {"now": 0.0, "attrs": [0, 0, 0, 0, 0, 0, []], "raw": False, "closed": []}

    monkeypatch.setattr(os, "open", lambda path, flags: 42)
    monkeypatch.setattr(os, "close", state["closed"].append)
    monkeypatch.setattr(time, "monotonic", lambda: state["now"])

    def fake_setraw(fd, when=termios.TCSAFLUSH):
        state["raw"] = True

    def fake_tcgetattr(fd):
        return list(state["attrs"])

    def fake_tcsetattr(fd, when, attrs):
        state["attrs"] = list(attrs)

    def fake_write(fd, data):
        sent.append(data.decode("ascii").rstrip("\n"))
        if reply is not None:
            rx.extend(reply)
        return len(data)

    def fake_select(r, w, x, timeout):
        if rx:
            return (r, [], [])
        state["now"] += timeout
        return ([], [], [])

    def fake_read(fd, n):
        chunk = bytes(rx[:n])
        del rx[:n]
        return chunk

    monkeypatch.setattr(tty, "setraw", fake_setraw)
    monkeypatch.setattr(termios, "tcgetattr", fake_tcgetattr)
    monkeypatch.setattr(termios, "tcsetattr", fake_tcsetattr)
    monkeypatch.setattr(os, "write", fake_write)
    monkeypatch.setattr(select, "select", fake_select)
    monkeypatch.setattr(os, "read", fake_read)
    return sent, state


class TestDeviceBackend:
    def test_exchange_with_ready_ok_and_wait(self, monkeypatch):
        sent, state = mock_device(monkeypatch, reply=b"OK\n", initial=b"READY\r\n")
        sleeps = []
        monkeypatch.setattr(time, "sleep", sleeps.append)

        code = "leds 1; set 0 color #FF0000; set 0 brightness 50%; on 0; wait 250ms; wait 0ms; off 0;"
        with DeviceBackend("/dev/fake", baudrate=115200) as backend:
            backend.open()
            result = Interpreter(code, backend=backend).eval()

        assert state["raw"] is True
        assert state["attrs"][0] & termios.IGNBRK
        assert state["attrs"][4] == termios.B115200
        assert state["attrs"][5] == termios.B115200
        assert state["attrs"][2] & (termios.CS8 | termios.CREAD | termios.CLOCAL)
        assert not (state["attrs"][2] & (termios.PARENB | termios.CSTOPB | termios.CRTSCTS))
        assert len(sent) == 5
        assert sent[3] == "F" + "800000" + "000000" * 7
        assert result.frames == sent
        assert sleeps == [0.25]

    def test_wait_ready_ignores_boot_noise_and_glitches(self, monkeypatch):
        sent, _ = mock_device(
            monkeypatch,
            reply=b"OK\n",
            initial=b"booting...\r\nNOT READY\n\x00\xffREADY\r\n",
        )

        with DeviceBackend("/dev/fake", startup_wait=1.0) as backend:
            result = Interpreter("leds 1;", backend=backend).eval()

        assert len(sent) == 1
        assert result.frames == sent

    @pytest.mark.parametrize("initial", [b"", b"booting...\n", b"NOT READY\n"])
    def test_wait_ready_timeout_closes_fd(self, monkeypatch, initial):
        sent, state = mock_device(monkeypatch, reply=b"OK\n", initial=initial)

        backend = DeviceBackend("/dev/fake", startup_wait=0.5)
        with pytest.raises(DeviceError, match="timeout waiting for READY"):
            backend.open()

        assert sent == []
        assert state["closed"] == [42]
        assert backend._fd is None

    def test_custom_device_led_count_and_validation(self, monkeypatch):
        sent, _ = mock_device(monkeypatch, reply=b"OK\n", initial=b"READY\n")

        with DeviceBackend("/dev/fake", led_count=10, startup_wait=0.5) as backend:
            result = Interpreter("leds 10; set 9 color #00FF00; on 9;", backend=backend).eval()

        assert result.frames[-1] == "F" + "000000" * 9 + "00FF00"
        assert len(sent[-1]) == 1 + 10 * 6

        with pytest.raises(DeviceError, match="must be positive"):
            DeviceBackend("/dev/fake", led_count=0)
        with pytest.raises(DeviceError, match="unsupported baudrate"):
            DeviceBackend("/dev/fake", baudrate=12345)
        with pytest.raises(DeviceError, match="startup wait must be non-negative"):
            DeviceBackend("/dev/fake", startup_wait=-0.1)

    def test_guards_and_invalid_state(self, tmp_path):
        backend = DeviceBackend(str(tmp_path / "no_such_port"))
        backend.close()

        with pytest.raises(DeviceError, match="cannot open device"):
            backend.open()
        with pytest.raises(DeviceError, match="not open"):
            backend._read_line(0.1)
        with pytest.raises(DeviceError, match="not open"):
            backend._send_frame("F" + "000000" * 8)
        with pytest.raises(DeviceError, match="at most 8 LEDs"):
            backend.on_state(0, [Led() for _ in range(9)], list(range(9)))

    def test_configure_port_error_closes_fd(self, monkeypatch):
        closed = []
        monkeypatch.setattr(os, "open", lambda path, flags: 42)
        monkeypatch.setattr(os, "close", closed.append)
        monkeypatch.setattr(tty, "setraw", lambda fd, when=termios.TCSAFLUSH: (_ for _ in ()).throw(termios.error("bad tty")))

        backend = DeviceBackend("/dev/fake")
        with pytest.raises(DeviceError, match="cannot open device"):
            backend.open()
        assert closed == [42]
        assert backend._fd is None

    @pytest.mark.parametrize(
        "reply, expected_msg",
        [
            (b"ERR\n", "rejected frame"),
            (b"WHAT\n", "unexpected device response"),
            (None, "timeout"),
        ],
    )
    def test_bad_responses_and_timeout(self, monkeypatch, reply, expected_msg):
        mock_device(monkeypatch, reply=reply, initial=b"READY\n")

        with pytest.raises(DeviceError, match=expected_msg):
            with DeviceBackend("/dev/fake", timeout=0.05, startup_wait=0.5) as backend:
                Interpreter("leds 1;", backend=backend).eval()

    def test_io_edge_cases(self, monkeypatch):
        backend = DeviceBackend("/dev/fake", startup_wait=0.5)
        backend._fd = 42

        assert backend._read_line(0.0) is None

        monkeypatch.setattr(select, "select", lambda r, w, x, t: (r, [], []))
        monkeypatch.setattr(os, "read", lambda fd, n: b"")
        assert backend._read_line(1.0) is None
        with pytest.raises(DeviceError, match="timeout waiting for READY"):
            backend._wait_ready()

        def fail(*args):
            raise OSError("io fail")

        monkeypatch.setattr(os, "read", fail)
        with pytest.raises(DeviceError, match="device read error"):
            backend._read_line(1.0)
        with pytest.raises(DeviceError, match="device read error"):
            backend._wait_ready()

        monkeypatch.setattr(os, "write", fail)
        with pytest.raises(DeviceError, match="device write error"):
            backend._send_frame("F" + "000000" * 8)
