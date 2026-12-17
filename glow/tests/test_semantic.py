import pytest

from interpreter.nodes import Node
from interpreter.parser import Parser
from interpreter.semantic import NodeVisitor, SemanticAnalyzer


class DummyNode(Node):
    pass


class TestSemantic:
    def test_valid_program(self):
        code = (
            "leds 3;\n"
            "set all color #00AAFF;\n"
            "set 2 brightness 0%;\n"
            "on 0;\n"
            "off all;\n"
            "wait 1s;\n"
            "repeat 0 { on 2; }\n"
        )
        assert SemanticAnalyzer(Parser(code).parse()).analyze() == []

    def test_non_positive_led_count(self):
        errors = SemanticAnalyzer(Parser("leds 0; on 0;").parse()).analyze()
        assert [str(e) for e in errors] == [
            "1:6: semantic: led count should be greater than zero"
        ]

    def test_invalid_index_brightness_and_repeat_zero_body(self):
        code = (
            "leds 3;\n"
            "set 5 brightness 150%;\n"
            "repeat 0 {\n"
            "  set 3 color #FF0000;\n"
            "  on 9;\n"
            "  off 4;\n"
            "}\n"
        )
        errors = SemanticAnalyzer(Parser(code).parse()).analyze()
        assert [str(e) for e in errors] == [
            "2:5: semantic: led index 5 out of range 0..2",
            "2:18: semantic: brightness 150% out of range 0..100%",
            "4:7: semantic: led index 3 out of range 0..2",
            "5:6: semantic: led index 9 out of range 0..2",
            "6:7: semantic: led index 4 out of range 0..2",
        ]

    def test_wait_and_repeat_limits(self):
        code = (
            "leds 1;\n"
            f"wait {SemanticAnalyzer.MAX_WAIT_MS + 1}ms;\n"
            f"wait {SemanticAnalyzer.MAX_WAIT_MS // 1000 + 1}s;\n"
            f"repeat {SemanticAnalyzer.MAX_REPEATS + 1} {{ on 0; }}\n"
        )
        errors = SemanticAnalyzer(Parser(code).parse()).analyze()
        assert len(errors) == 3

    def test_unknown_node_raises(self):
        with pytest.raises(ValueError, match="no visitor"):
            NodeVisitor().visit(DummyNode())
