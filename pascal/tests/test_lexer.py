import pytest

from interpreter.errors import LexicalError
from interpreter.lexer import Lexer
from interpreter.token import Token, TokenType


class TestLexer:
    def test_empty_input(self):
        assert Lexer("").tokenize() == [Token(TokenType.EOF, "", 1, 1)]

    def test_whitespace_only(self):
        assert Lexer("  \t\n  ").tokenize() == [Token(TokenType.EOF, "", 2, 3)]

    def test_empty_program(self):
        tokens = Lexer("BEGIN\nEND.").tokenize()
        assert tokens == [
            Token(TokenType.BEGIN, "BEGIN", 1, 1),
            Token(TokenType.END, "END", 2, 1),
            Token(TokenType.DOT, ".", 2, 4),
            Token(TokenType.EOF, "", 2, 5),
        ]

    def test_keywords_case_insensitive(self):
        tokens = Lexer("BEGIN Begin begin END End end").tokenize()
        assert [t.type_ for t in tokens] == [
            TokenType.BEGIN,
            TokenType.BEGIN,
            TokenType.BEGIN,
            TokenType.END,
            TokenType.END,
            TokenType.END,
            TokenType.EOF,
        ]

    def test_identifiers_case_sensitive_and_not_keywords(self):
        tokens = Lexer("x X _a1 begin1 end_").tokenize()
        assert tokens == [
            Token(TokenType.ID, "x", 1, 1),
            Token(TokenType.ID, "X", 1, 3),
            Token(TokenType.ID, "_a1", 1, 5),
            Token(TokenType.ID, "begin1", 1, 9),
            Token(TokenType.ID, "end_", 1, 16),
            Token(TokenType.EOF, "", 1, 20),
        ]

    @pytest.mark.parametrize(
        "text, expected",
        [
            (
                "12",
                [
                    Token(TokenType.NUMBER, "12", 1, 1),
                    Token(TokenType.EOF, "", 1, 3),
                ],
            ),
            (
                "0.5",
                [
                    Token(TokenType.NUMBER, "0.5", 1, 1),
                    Token(TokenType.EOF, "", 1, 4),
                ],
            ),
            (
                "5.",
                [
                    Token(TokenType.NUMBER, "5", 1, 1),
                    Token(TokenType.DOT, ".", 1, 2),
                    Token(TokenType.EOF, "", 1, 3),
                ],
            ),
            (
                ".5",
                [
                    Token(TokenType.DOT, ".", 1, 1),
                    Token(TokenType.NUMBER, "5", 1, 2),
                    Token(TokenType.EOF, "", 1, 3),
                ],
            ),
        ],
    )
    def test_numbers_and_dots(self, text, expected):
        assert Lexer(text).tokenize() == expected

    def test_operators_and_assign(self):
        tokens = Lexer("x := 1 + 2 - 3 * 4 / 5").tokenize()
        assert tokens == [
            Token(TokenType.ID, "x", 1, 1),
            Token(TokenType.ASSIGN, ":=", 1, 3),
            Token(TokenType.NUMBER, "1", 1, 6),
            Token(TokenType.OPERATOR, "+", 1, 8),
            Token(TokenType.NUMBER, "2", 1, 10),
            Token(TokenType.OPERATOR, "-", 1, 12),
            Token(TokenType.NUMBER, "3", 1, 14),
            Token(TokenType.OPERATOR, "*", 1, 16),
            Token(TokenType.NUMBER, "4", 1, 18),
            Token(TokenType.OPERATOR, "/", 1, 20),
            Token(TokenType.NUMBER, "5", 1, 22),
            Token(TokenType.EOF, "", 1, 23),
        ]

    def test_separators(self):
        tokens = Lexer("( );.").tokenize()
        assert tokens == [
            Token(TokenType.LPAREN, "(", 1, 1),
            Token(TokenType.RPAREN, ")", 1, 3),
            Token(TokenType.SEMI, ";", 1, 4),
            Token(TokenType.DOT, ".", 1, 5),
            Token(TokenType.EOF, "", 1, 6),
        ]

    @pytest.mark.parametrize(
        "text, expected_pos",
        [
            (":", "1:1"),
            ("x : = 1", "1:3"),
        ],
    )
    def test_lone_colon_raises_lexical_error(self, text, expected_pos):
        with pytest.raises(LexicalError) as exc_info:
            Lexer(text).tokenize()

        assert str(exc_info.value).startswith(f"{expected_pos}: lexical:")

    @pytest.mark.parametrize(
        "text, expected_pos",
        [
            ("x = 1", "1:3"),
            ("x := 1 # comment", "1:8"),
            ("BEGIN\n  y := 1;\n  $\nEND.", "3:3"),
        ],
    )
    def test_unexpected_character_raises_lexical_error(self, text, expected_pos):
        with pytest.raises(LexicalError) as exc_info:
            Lexer(text).tokenize()

        assert str(exc_info.value).startswith(f"{expected_pos}: lexical:")
