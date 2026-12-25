import os
import select
import subprocess
import sys
import termios
import time
import tty
from pathlib import Path

from interpreter.cli import HELP_MESSAGE, USAGE_MESSAGE, main


class TestCLI:
    def test_help_and_bad_args(self, monkeypatch, capsys):
        monkeypatch.setattr(sys, "argv", ["main.py"])
        assert main() == 1
        assert HELP_MESSAGE in capsys.readouterr().err

        monkeypatch.setattr(sys, "argv", ["main.py", "--help"])
        assert main() == 0
        assert HELP_MESSAGE in capsys.readouterr().out

        for argv in [
            ["main.py", "a.glow", "b.glow"],
            ["main.py", "--bad", "a.glow"],
            ["main.py", "a.glow", "--device"],
            ["main.py", "--device", "/dev/pts/1"],
            ["main.py", "a.glow", "--device", "/dev/pts/1", "--device", "/dev/pts/2"],
            ["main.py", "a.glow", "--device-leds"],
            ["main.py", "a.glow", "--device-leds", "abc"],
            ["main.py", "a.glow", "--device-leds", "0"],
            ["main.py", "a.glow", "--device-leds", "8", "--device-leds", "16"],
            ["main.py", "a.glow", "--baud"],
            ["main.py", "a.glow", "--baud", "abc"],
            ["main.py", "a.glow", "--baud", "0"],
            ["main.py", "a.glow", "--baud", "9600", "--baud", "115200"],
            ["main.py", "a.glow", "--startup-wait"],
            ["main.py", "a.glow", "--startup-wait", "abc"],
            ["main.py", "a.glow", "--startup-wait", "-1"],
            ["main.py", "a.glow", "--startup-wait", "1", "--startup-wait", "2"],
        ]:
            monkeypatch.setattr(sys, "argv", argv)
            assert main() == 1
            assert USAGE_MESSAGE in capsys.readouterr().err

    def test_file_read_errors(self, monkeypatch, capsys, tmp_path):
        monkeypatch.setattr(sys, "argv", ["main.py", str(tmp_path / "missing.glow")])
        assert main() == 1
        assert capsys.readouterr().err.strip() != ""

        bad = tmp_path / "bad.glow"
        bad.write_bytes(b"\xff\xfe\xfd")
        monkeypatch.setattr(sys, "argv", ["main.py", str(bad)])
        assert main() == 1
        assert capsys.readouterr().err.strip() != ""

    def test_simulation_success_and_errors(self, monkeypatch, capsys, tmp_path):
        prog = tmp_path / "prog.glow"
        prog.write_text("leds 1;\nset 0 color #FF0000;\non 0;\nwait 500ms;\noff 0;\n", encoding="utf-8")
        monkeypatch.setattr(sys, "argv", ["main.py", str(prog)])
        assert main() == 0
        captured = capsys.readouterr()
        assert captured.err == ""
        assert captured.out.endswith("500ms: LED 0 off, color #FF0000, brightness 100%\nTotal time: 500ms\n")

        prog.write_text("leds 1;\nset 0 color #ZZZ;\n", encoding="utf-8")
        assert main() == 1
        assert f"{prog}:2:13: lexical:" in capsys.readouterr().err

        prog.write_text("leds 3;\nset 5 brightness 150%;\n", encoding="utf-8")
        assert main() == 1
        err_lines = capsys.readouterr().err.strip().splitlines()
        assert len(err_lines) == 2

    def test_device_mode_success_and_error(self, monkeypatch, capsys, tmp_path):
        prog = tmp_path / "dev.glow"
        prog.write_text("leds 1; on 0; wait 50ms; off 0;\n", encoding="utf-8")

        monkeypatch.setattr(sys, "argv", ["main.py", str(prog), "--device", str(tmp_path / "nope")])
        assert main() == 1
        assert capsys.readouterr().err.startswith("device: ")

        rx = bytearray(b"READY\n")
        now = [0.0]

        def fake_select(r, w, x, timeout):
            if rx:
                return (r, [], [])
            now[0] += timeout
            return ([], [], [])

        monkeypatch.setattr(os, "open", lambda path, flags: 42)
        monkeypatch.setattr(os, "close", lambda fd: None)
        monkeypatch.setattr(tty, "setraw", lambda fd, when=termios.TCSAFLUSH: None)
        monkeypatch.setattr(termios, "tcgetattr", lambda fd: [0, 0, 0, 0, 0, 0, []])
        monkeypatch.setattr(termios, "tcsetattr", lambda fd, when, attrs: None)
        monkeypatch.setattr(time, "monotonic", lambda: now[0])
        monkeypatch.setattr(os, "write", lambda fd, data: (rx.extend(b"OK\n"), len(data))[1])
        monkeypatch.setattr(select, "select", fake_select)
        monkeypatch.setattr(os, "read", lambda fd, n: (chunk := bytes(rx[:n]), rx.__delitem__(slice(None, n)))[0])
        monkeypatch.setattr(time, "sleep", lambda _: None)

        monkeypatch.setattr(sys, "argv", ["main.py", "--device", "/dev/fake", str(prog)])
        assert main() == 0
        assert capsys.readouterr().out == "Sent 3 frames (total time: 50ms)\n"

        prog10 = tmp_path / "dev10.glow"
        prog10.write_text("leds 10; on 9;\n", encoding="utf-8")
        rx.extend(b"READY\n")
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "main.py",
                str(prog10),
                "--device",
                "/dev/fake",
                "--device-leds",
                "10",
                "--baud",
                "9600",
                "--startup-wait",
                "0.5",
            ],
        )
        assert main() == 0
        assert capsys.readouterr().out == "Sent 2 frames (total time: 0ms)\n"

    def test_main_script_subprocess(self, tmp_path):
        main_py = Path(__file__).resolve().parent.parent / "main.py"
        prog = tmp_path / "ok.glow"
        prog.write_text("leds 1; on 0;", encoding="utf-8")
        res = subprocess.run([sys.executable, str(main_py), str(prog)], capture_output=True, text=True)
        assert res.returncode == 0
        assert "Total time: 0ms" in res.stdout
