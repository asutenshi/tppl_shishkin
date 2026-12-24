from pathlib import Path
import subprocess
import sys

from collector import cli
from collector.config import DEFAULT_CONNECTIONS_PER_SERVER, DEFAULT_DURATION, HOST_ENV_VAR
from collector.storage import ServerStats


class TestCLI:
    def test_help_defaults_and_bad_args(self, monkeypatch, capsys):
        monkeypatch.delenv(HOST_ENV_VAR, raising=False)

        for flag in ("-h", "--help"):
            assert cli.main([flag]) == 0
            assert "--duration" in capsys.readouterr().out

        parser = cli.build_parser()
        defaults = parser.parse_args([])
        assert (defaults.host, defaults.duration, defaults.connections) == (
            None,
            DEFAULT_DURATION,
            DEFAULT_CONNECTIONS_PER_SERVER,
        )
        parsed = parser.parse_args(["--duration=120", "--connections", "2", "--host", "127.0.0.1"])
        assert (parsed.host, parsed.duration, parsed.connections) == ("127.0.0.1", 120.0, 2)

        for argv in (
            [],
            ["--unknown"],
            ["positional"],
            ["--host", "127.0.0.1", "--duration"],
            ["--host", "127.0.0.1", "--duration", "abc"],
            ["--host", "127.0.0.1", "--duration", "-5"],
            ["--host", "127.0.0.1", "--duration", "nan"],
            ["--host", "127.0.0.1", "--connections", "abc"],
            ["--host", "127.0.0.1", "--connections", "0"],
            ["--host", "127.0.0.1", "--connections", "5"],
            ["--host", ""],
        ):
            assert cli.main(argv) == 2
            assert "usage:" in capsys.readouterr().err

    def test_main_flag_env_oserror_and_subprocess(self, monkeypatch, capsys):
        captured = {}

        def fake_collect(**kwargs):
            captured.clear()
            captured.update(kwargs)
            return {
                "server1": ServerStats(10, 9, 8),
                "server2": ServerStats(20, 20, 15),
            }

        monkeypatch.setattr(cli, "collect", fake_collect)
        assert cli.main(["--duration", "15", "--connections", "3", "--host", "10.0.0.1"]) == 0
        assert captured == {"host": "10.0.0.1", "duration": 15.0, "connections_per_server": 3}
        assert capsys.readouterr().out == (
            "server1: received=10, valid=9, saved=8\n"
            "server2: received=20, valid=20, saved=15\n"
        )

        monkeypatch.setenv(HOST_ENV_VAR, "192.0.2.10")
        assert cli.main(["--duration", "5"]) == 0
        assert captured["host"] == "192.0.2.10"
        capsys.readouterr()

        monkeypatch.setattr(cli, "collect", lambda **kw: (_ for _ in ()).throw(OSError("disk full")))
        assert cli.main(["--host", "127.0.0.1"]) == 1
        assert "disk full" in capsys.readouterr().err

        main_py = Path(__file__).resolve().parent.parent / "main.py"
        res = subprocess.run([sys.executable, str(main_py), "--help"], capture_output=True, text=True)
        assert res.returncode == 0 and "--duration" in res.stdout
