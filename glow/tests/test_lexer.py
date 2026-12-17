import pytest

from interpreter.errors import LexicalError
from interpreter.lexer import Lexer
from interpreter.token import Token, TokenType


class TestLexer:
    def test_empty_and_comments(self):
        assert Lexer("").tokenize() == [Token(TokenType.EOF, "", 1, 1)]
        assert Lexer("  // comment\n\t// end").tokenize() == [
            Token(TokenType.EOF, "", 2, 8)
        ]

    def test_valid_program_tokens(self):
        code = (
            "leds 8;\n"
            "set all color #FF00aa;\n"
            "set 0 brightness 50%;\n"
            "repeat 3 {\n"
            "  on all;\n"
            "  wait 500ms;\n"
            "  off 0;\n"
            "  wait 1 s;\n"
            "}\n"
        )
        tokens = Lexer(code).tokenize()
        assert tokens == [
            Token(TokenType.LEDS, "leds", 1, 1),
            Token(TokenType.NUMBER, "8", 1, 6),
            Token(TokenType.SEMI, ";", 1, 7),
            Token(TokenType.SET, "set", 2, 1),
            Token(TokenType.ALL, "all", 2, 5),
            Token(TokenType.COLOR, "color", 2, 9),
            Token(TokenType.COLOR_LITERAL, "#FF00aa", 2, 15),
            Token(TokenType.SEMI, ";", 2, 22),
            Token(TokenType.SET, "set", 3, 1),
            Token(TokenType.NUMBER, "0", 3, 5),
            Token(TokenType.BRIGHTNESS, "brightness", 3, 7),
            Token(TokenType.NUMBER, "50", 3, 18),
            Token(TokenType.PERCENT, "%", 3, 20),
            Token(TokenType.SEMI, ";", 3, 21),
            Token(TokenType.REPEAT, "repeat", 4, 1),
            Token(TokenType.NUMBER, "3", 4, 8),
            Token(TokenType.LBRACE, "{", 4, 10),
            Token(TokenType.ON, "on", 5, 3),
            Token(TokenType.ALL, "all", 5, 6),
            Token(TokenType.SEMI, ";", 5, 9),
            Token(TokenType.WAIT, "wait", 6, 3),
            Token(TokenType.NUMBER, "500", 6, 8),
            Token(TokenType.TIME_UNIT, "ms", 6, 11),
            Token(TokenType.SEMI, ";", 6, 13),
            Token(TokenType.OFF, "off", 7, 3),
            Token(TokenType.NUMBER, "0", 7, 7),
            Token(TokenType.SEMI, ";", 7, 8),
            Token(TokenType.WAIT, "wait", 8, 3),
            Token(TokenType.NUMBER, "1", 8, 8),
            Token(TokenType.TIME_UNIT, "s", 8, 10),
            Token(TokenType.SEMI, ";", 8, 11),
            Token(TokenType.RBRACE, "}", 9, 1),
            Token(TokenType.EOF, "", 10, 1),
        ]

    @pytest.mark.parametrize(
        "code, expected_pos",
        [
            ("leds 8;\nfoo 1;", "2:1"),
            ("set 0 color #FFF;", "1:13"),
            ("set 0 color #GGGGGG;", "1:13"),
            ("leds 8; @", "1:9"),
            ("leds 8; / 2", "1:9"),
        ],
    )
    def test_lexical_errors(self, code, expected_pos):
        with pytest.raises(LexicalError) as exc_info:
            Lexer(code).tokenize()

        assert str(exc_info.value).startswith(f"{expected_pos}: lexical:")
