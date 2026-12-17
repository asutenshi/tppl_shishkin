import pytest

from interpreter.errors import ParserError
from interpreter.nodes import (
    Program,
    Repeat,
    SetBrightness,
    SetColor,
    TurnOff,
    TurnOn,
    Wait,
)
from interpreter.parser import Parser
from interpreter.token import Token, TokenType


class TestParser:
    def test_valid_program_ast(self):
        code = (
            "leds 2;\n"
            "set 0 color #FF0000;\n"
            "set all brightness 75%;\n"
            "on 0;\n"
            "off all;\n"
            "wait 250ms;\n"
            "repeat 2 { repeat 0 {} wait 1s; }\n"
        )
        ast = Parser(code).parse()
        assert ast == Program(
            Token(TokenType.NUMBER, "2", 1, 6),
            [
                SetColor(
                    Token(TokenType.NUMBER, "0", 2, 5),
                    Token(TokenType.COLOR_LITERAL, "#FF0000", 2, 13),
                ),
                SetBrightness(
                    Token(TokenType.ALL, "all", 3, 5),
                    Token(TokenType.NUMBER, "75", 3, 20),
                ),
                TurnOn(Token(TokenType.NUMBER, "0", 4, 4)),
                TurnOff(Token(TokenType.ALL, "all", 5, 5)),
                Wait(
                    Token(TokenType.NUMBER, "250", 6, 6),
                    Token(TokenType.TIME_UNIT, "ms", 6, 9),
                ),
                Repeat(
                    Token(TokenType.NUMBER, "2", 7, 8),
                    [
                        Repeat(Token(TokenType.NUMBER, "0", 7, 19), []),
                        Wait(
                            Token(TokenType.NUMBER, "1", 7, 29),
                            Token(TokenType.TIME_UNIT, "s", 7, 30),
                        ),
                    ],
                ),
            ],
        )

    @pytest.mark.parametrize(
        "code, expected_pos",
        [
            ("", "1:1"),
            ("leds 3", "1:7"),
            ("leds 3;\non;", "2:3"),
            ("leds 3;\nset 0 on;", "2:7"),
            ("leds 3;\nrepeat 2 {\n  on 0;\n", "4:1"),
            ("leds 3;\n}", "2:1"),
        ],
    )
    def test_syntax_errors(self, code, expected_pos):
        with pytest.raises(ParserError) as exc_info:
            Parser(code).parse()

        assert str(exc_info.value).startswith(f"{expected_pos}: syntax:")
