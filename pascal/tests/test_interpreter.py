import pytest

from interpreter.errors import RuntimeError as PascalRuntimeError
from interpreter.interpreter import Interpreter
from interpreter.nodes import BinOp, Node, Number, UnaryOp
from interpreter.token import Token, TokenType


class DummyNode(Node):
    pass


def assert_result_with_types(actual: dict, expected: dict) -> None:
    assert actual == expected
    for key, expected_val in expected.items():
        assert type(actual[key]) is type(expected_val), (
            f"key {key!r}: expected {type(expected_val).__name__}, "
            f"got {type(actual[key]).__name__}"
        )


class TestInterpreter:
    def test_example_1_empty_program(self):
        assert_result_with_types(Interpreter("BEGIN\nEND.").eval(), {})

    def test_example_2_arithmetic(self):
        code = (
            "BEGIN\n"
            "  x := 2 + 3 * (2 + 3);\n"
            "  y := 2 / 2 - 2 + 3 * ((1 + 1) + (1 + 1));\n"
            "END."
        )
        assert_result_with_types(Interpreter(code).eval(), {"x": 17, "y": 11.0})

    def test_example_3_nested_block(self):
        code = (
            "BEGIN\n"
            "  y := 2;\n"
            "  BEGIN\n"
            "    a := 3;\n"
            "    a := a;\n"
            "    b := 10 + a + 10 * y / 4;\n"
            "    c := a - b\n"
            "  END;\n"
            "  x := 11;\n"
            "END."
        )
        assert_result_with_types(Interpreter(code).eval(), {"x": 11, "y": 2})

    def test_example_4_unary_and_float_division(self):
        code = (
            "BEGIN\n"
            "  a := -7 / 2;\n"
            "  b := +3 * -2;\n"
            "END."
        )
        assert_result_with_types(Interpreter(code).eval(), {"a": -3.5, "b": -6})

    def test_example_5_float_literals(self):
        code = (
            "BEGIN\n"
            "  a := 1.5;\n"
            "  b := a * 2;\n"
            "  c := 1 / 4;\n"
            "  d := a + 1;\n"
            "  e := 4 / 2\n"
            "END."
        )
        assert_result_with_types(
            Interpreter(code).eval(),
            {"a": 1.5, "b": 3.0, "c": 0.25, "d": 2.5, "e": 2.0},
        )

    def test_example_6_outer_scope_assignment(self):
        code = (
            "BEGIN\n"
            "  x := 1;\n"
            "  BEGIN\n"
            "    x := x + 1;\n"
            "    y := 10\n"
            "  END;\n"
            "  z := x\n"
            "END."
        )
        assert_result_with_types(Interpreter(code).eval(), {"x": 2, "z": 2})

    def test_deep_nested_scopes_no_shadowing(self):
        code = (
            "BEGIN\n"
            "  x := 1;\n"
            "  BEGIN\n"
            "    y := 10;\n"
            "    BEGIN\n"
            "      x := x + y;\n"
            "      x := x + 1;\n"
            "      y := y + 5;\n"
            "      z := 99\n"
            "    END;\n"
            "    x := x + y\n"
            "  END\n"
            "END."
        )
        assert_result_with_types(Interpreter(code).eval(), {"x": 27})

    def test_case_sensitive_vars_and_extra_semicolons(self):
        code = "begin ; ; x := 1; X := 2; ; end."
        assert_result_with_types(Interpreter(code).eval(), {"x": 1, "X": 2})

    def test_unary_preserves_int_and_float_types(self):
        code = "BEGIN a := --5; b := -+3.5; c := +4.0; d := +4 END."
        assert_result_with_types(
            Interpreter(code).eval(),
            {"a": 5, "b": -3.5, "c": 4.0, "d": 4},
        )

    def test_example_7_undefined_variable(self):
        code = "BEGIN\n    x := y + 1\nEND."
        with pytest.raises(PascalRuntimeError) as exc_info:
            Interpreter(code).eval()

        assert str(exc_info.value) == "2:10: runtime: undefined variable 'y'"

    def test_self_referencing_undefined_variable(self):
        with pytest.raises(PascalRuntimeError) as exc_info:
            Interpreter("BEGIN x := x + 1 END.").eval()

        assert str(exc_info.value) == "1:12: runtime: undefined variable 'x'"

    def test_variable_out_of_scope_after_inner_block(self):
        code = "BEGIN\n  BEGIN a := 1 END;\n  b := a\nEND."
        with pytest.raises(PascalRuntimeError) as exc_info:
            Interpreter(code).eval()

        assert str(exc_info.value) == "3:8: runtime: undefined variable 'a'"

    @pytest.mark.parametrize(
        "code, expected_pos",
        [
            ("BEGIN\n    x := 1 / 0\nEND.", "2:12"),
            ("BEGIN x := 1 / 0.0 END.", "1:14"),
            ("BEGIN x := 10 / (2 - 2) END.", "1:15"),
        ],
    )
    def test_division_by_zero(self, code, expected_pos):
        with pytest.raises(PascalRuntimeError) as exc_info:
            Interpreter(code).eval()

        assert str(exc_info.value) == f"{expected_pos}: runtime: division by zero"

    def test_unknown_node_raises_value_error(self):
        with pytest.raises(ValueError, match="no visitor"):
            Interpreter("BEGIN END.").visit(DummyNode())

    def test_invalid_unary_op_raises_value_error(self):
        bad_node = UnaryOp(
            Token(TokenType.OPERATOR, "*", 1, 1),
            Number(Token(TokenType.NUMBER, "1", 1, 2)),
        )
        with pytest.raises(ValueError, match="invalid unary operator"):
            Interpreter("BEGIN END.").visit(bad_node)

    def test_invalid_binop_raises_runtime_error(self):
        bad_node = BinOp(
            Number(Token(TokenType.NUMBER, "1", 1, 1)),
            Token(TokenType.OPERATOR, "%", 1, 3),
            Number(Token(TokenType.NUMBER, "2", 1, 5)),
        )
        with pytest.raises(PascalRuntimeError) as exc_info:
            Interpreter("BEGIN END.").visit(bad_node)

        assert str(exc_info.value).startswith("1:3: runtime: invalid operator")
