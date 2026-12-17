import pytest

from interpreter.errors import SemanticErrorList
from interpreter.interpreter import ExecutionBackend, Interpreter, build_frame
from interpreter.led import Led


class TestInterpreter:
    def test_spec_trace_and_frames(self):
        code = (
            "leds 1;\n"
            "set 0 color #FF0000;\n"
            "on 0;\n"
            "wait 500ms;\n"
            "off 0;\n"
        )
        interp = Interpreter(code)
        result = interp.eval()

        assert result.trace == [
            "0ms: LED 0 off, color #000000, brightness 100%",
            "0ms: LED 0 off, color #FF0000, brightness 100%",
            "0ms: LED 0 on, color #FF0000, brightness 100%",
            "500ms: LED 0 off, color #FF0000, brightness 100%",
        ]
        assert result.total_time_ms == 500
        assert result.frames[2] == "F" + "FF0000" + "000000" * 7
        assert interp.eval().trace == result.trace

    def test_color_preserved_after_off_and_brightness_rounding(self):
        code = (
            "leds 1;\n"
            "set 0 color #00aaff;\n"
            "set 0 brightness 50%;\n"
            "on 0;\n"
            "off 0;\n"
            "on 0;\n"
        )
        result = Interpreter(code).eval()
        assert result.leds == [Led(is_on=True, color="#00AAFF", brightness=50)]
        assert result.frames[-2] == "F" + "000000" * 8
        assert result.frames[-1] == "F" + "005580" + "000000" * 7
        assert Led(True, "#010203", 1).effective_hex() == "010101"
        assert len(build_frame(result.leds)) == 49
        assert build_frame(result.leds, 2) == "F005580000000"

    def test_all_commands_and_blinking(self):
        code = (
            "leds 8;\n"
            "set all color #FF0000;\n"
            "set all brightness 50%;\n"
            "repeat 3 {\n"
            "  on all;\n"
            "  wait 500ms;\n"
            "  off all;\n"
            "  wait 500ms;\n"
            "}\n"
        )
        result = Interpreter(code).eval()
        assert result.total_time_ms == 3000
        assert result.frames.count("F" + "800000" * 8) == 3
        assert result.frames[-1] == "F" + "000000" * 8

    def test_repeat_zero_nested_loops_and_time(self):
        code = (
            "leds 2;\n"
            "repeat 0 { on 1; wait 10s; }\n"
            "repeat 2 {\n"
            "  on 0;\n"
            "  wait 250ms;\n"
            "  repeat 2 { wait 1s; }\n"
            "  off 0;\n"
            "  wait 0ms;\n"
            "}\n"
        )
        result = Interpreter(code).eval()
        assert result.total_time_ms == 4500
        assert result.leds[0].is_on is False
        assert result.leds[1].is_on is False

    def test_semantic_error_and_base_backend(self):
        with pytest.raises(SemanticErrorList) as exc_info:
            Interpreter("leds 2; set 5 brightness 150%;").eval()
        assert len(exc_info.value.errors) == 2

        res = Interpreter("leds 1; on 0; wait 10ms;", backend=ExecutionBackend()).eval()
        assert res.total_time_ms == 10
        assert res.trace == []
