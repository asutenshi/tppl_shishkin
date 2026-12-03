import subprocess
import sys
from pathlib import Path

import pytest

from interpreter.cli import HELP_MESSAGE, USAGE_MESSAGE, main


class TestCLI:
    def test_no_args_prints_help_and_returns_1(self, monkeypatch, capsys):
        monkeypatch.setattr(sys, "argv", ["main.py"])
        assert main() == 1
        captured = capsys.readouterr()
        assert captured.out == ""
        assert HELP_MESSAGE in captured.err

    def test_too_many_args_prints_usage_and_returns_1(self, monkeypatch, capsys):
        monkeypatch.setattr(sys, "argv", ["main.py", "a.pas", "b.pas"])
        assert main() == 1
        captured = capsys.readouterr()
        assert captured.out == ""
        assert USAGE_MESSAGE in captured.err

    def test_missing_file_returns_1(self, monkeypatch, capsys, tmp_path):
        missing = tmp_path / "does_not_exist.pas"
        monkeypatch.setattr(sys, "argv", ["main.py", str(missing)])
        assert main() == 1
        captured = capsys.readouterr()
        assert captured.out == ""
        assert captured.err.strip() != ""

    def test_invalid_utf8_file_returns_1(self, monkeypatch, capsys, tmp_path):
        bad_file = tmp_path / "bad.pas"
        bad_file.write_bytes(b"\xff\xfe\xfd")
        monkeypatch.setattr(sys, "argv", ["main.py", str(bad_file)])
        assert main() == 1
        captured = capsys.readouterr()
        assert captured.out == ""
        assert captured.err.strip() != ""

    def test_valid_program_sorted_json_stdout(self, monkeypatch, capsys, tmp_path):
        prog = tmp_path / "prog.pas"
        prog.write_text(
            "BEGIN\n"
            "  y := 2 / 2 - 2 + 3 * ((1 + 1) + (1 + 1));\n"
            "  x := 2 + 3 * (2 + 3);\n"
            "END.\n",
            encoding="utf-8",
        )
        monkeypatch.setattr(sys, "argv", ["main.py", str(prog)])
        assert main() == 0
        captured = capsys.readouterr()
        assert captured.out == '{"x": 17, "y": 11.0}\n'
        assert captured.err == ""

    def test_empty_program_outputs_empty_json(self, monkeypatch, capsys, tmp_path):
        prog = tmp_path / "empty.pas"
        prog.write_text("BEGIN\nEND.\n", encoding="utf-8")
        monkeypatch.setattr(sys, "argv", ["main.py", str(prog)])
        assert main() == 0
        captured = capsys.readouterr()
        assert captured.out == "{}\n"
        assert captured.err == ""

    @pytest.mark.parametrize(
        "code, expected_suffix",
        [
            ("BEGIN\n  x := @\nEND.\n", ":2:8: lexical:"),
            ("BEGIN\n  x := 1\n  y := 2\nEND.\n", ":3:3: syntax:"),
            ("BEGIN\n  x := y + 1\nEND.\n", ":2:8: runtime: undefined variable 'y'"),
        ],
    )
    def test_interpreter_errors_stderr_and_exit_1(
        self, monkeypatch, capsys, tmp_path, code, expected_suffix
    ):
        prog = tmp_path / "err.pas"
        prog.write_text(code, encoding="utf-8")
        monkeypatch.setattr(sys, "argv", ["main.py", str(prog)])
        assert main() == 1
        captured = capsys.readouterr()
        assert captured.out == ""
        assert captured.err.strip().startswith(f"{prog}{expected_suffix}")

    def test_main_script_subprocess_success_and_error(self, tmp_path):
        main_py = Path(__file__).resolve().parent.parent / "main.py"

        ok_file = tmp_path / "ok.pas"
        ok_file.write_text("BEGIN b := 4 / 2; a := 1 END.", encoding="utf-8")
        res = subprocess.run(
            [sys.executable, str(main_py), str(ok_file)],
            capture_output=True,
            text=True,
        )
        assert res.returncode == 0
        assert res.stdout == '{"a": 1, "b": 2.0}\n'
        assert res.stderr == ""

        err_file = tmp_path / "err.pas"
        err_file.write_text("BEGIN x := 1 / 0 END.", encoding="utf-8")
        res_err = subprocess.run(
            [sys.executable, str(main_py), str(err_file)],
            capture_output=True,
            text=True,
        )
        assert res_err.returncode == 1
        assert res_err.stdout == ""
        assert res_err.stderr.strip() == f"{err_file}:1:14: runtime: division by zero"
