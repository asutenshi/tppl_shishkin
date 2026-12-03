import pytest

from interpreter.errors import ParserError
from interpreter.nodes import Assign, BinOp, Block, NoOp, Number, UnaryOp, Var
from interpreter.parser import Parser
from interpreter.token import Token, TokenType


class TestParser:
    def test_empty_program(self):
        ast = Parser("BEGIN\nEND.").parse()
        assert ast == Block([NoOp()])

    def test_extra_semicolons(self):
        ast = Parser("BEGIN ; ; END.").parse()
        assert ast == Block([NoOp(), NoOp(), NoOp()])

    def test_trailing_semicolon(self):
        ast = Parser("BEGIN x := 1; END.").parse()
        assert ast == Block(
            [
                Assign(
                    Var(Token(TokenType.ID, "x", 1, 7)),
                    Number(Token(TokenType.NUMBER, "1", 1, 12)),
                ),
                NoOp(),
            ]
        )

    def test_operator_precedence(self):
        ast = Parser("BEGIN x := 2 + 3 * 4 END.").parse()
        assert ast == Block(
            [
                Assign(
                    Var(Token(TokenType.ID, "x", 1, 7)),
                    BinOp(
                        Number(Token(TokenType.NUMBER, "2", 1, 12)),
                        Token(TokenType.OPERATOR, "+", 1, 14),
                        BinOp(
                            Number(Token(TokenType.NUMBER, "3", 1, 16)),
                            Token(TokenType.OPERATOR, "*", 1, 18),
                            Number(Token(TokenType.NUMBER, "4", 1, 20)),
                        ),
                    ),
                )
            ]
        )

    def test_left_associativity(self):
        ast = Parser("BEGIN x := 10 - 3 - 2; y := 20 / 4 / 2 END.").parse()
        assert isinstance(ast, Block)
        assert len(ast.statements) == 2

        sub_expr = ast.statements[0].expr
        assert sub_expr == BinOp(
            BinOp(
                Number(Token(TokenType.NUMBER, "10", 1, 12)),
                Token(TokenType.OPERATOR, "-", 1, 15),
                Number(Token(TokenType.NUMBER, "3", 1, 17)),
            ),
            Token(TokenType.OPERATOR, "-", 1, 19),
            Number(Token(TokenType.NUMBER, "2", 1, 21)),
        )

        div_expr = ast.statements[1].expr
        assert div_expr == BinOp(
            BinOp(
                Number(Token(TokenType.NUMBER, "20", 1, 29)),
                Token(TokenType.OPERATOR, "/", 1, 32),
                Number(Token(TokenType.NUMBER, "4", 1, 34)),
            ),
            Token(TokenType.OPERATOR, "/", 1, 36),
            Number(Token(TokenType.NUMBER, "2", 1, 38)),
        )

    def test_parentheses_override_precedence(self):
        ast = Parser("BEGIN x := (2 + 3) * 4 END.").parse()
        assert ast == Block(
            [
                Assign(
                    Var(Token(TokenType.ID, "x", 1, 7)),
                    BinOp(
                        BinOp(
                            Number(Token(TokenType.NUMBER, "2", 1, 13)),
                            Token(TokenType.OPERATOR, "+", 1, 15),
                            Number(Token(TokenType.NUMBER, "3", 1, 17)),
                        ),
                        Token(TokenType.OPERATOR, "*", 1, 20),
                        Number(Token(TokenType.NUMBER, "4", 1, 22)),
                    ),
                )
            ]
        )

    def test_unary_operators_and_variables(self):
        ast = Parser("BEGIN a := -7 / 2; b := +x * --2 END.").parse()
        assert isinstance(ast, Block)

        a_expr = ast.statements[0].expr
        assert a_expr == BinOp(
            UnaryOp(
                Token(TokenType.OPERATOR, "-", 1, 12),
                Number(Token(TokenType.NUMBER, "7", 1, 13)),
            ),
            Token(TokenType.OPERATOR, "/", 1, 15),
            Number(Token(TokenType.NUMBER, "2", 1, 17)),
        )

        b_expr = ast.statements[1].expr
        assert b_expr == BinOp(
            UnaryOp(
                Token(TokenType.OPERATOR, "+", 1, 25),
                Var(Token(TokenType.ID, "x", 1, 26)),
            ),
            Token(TokenType.OPERATOR, "*", 1, 28),
            UnaryOp(
                Token(TokenType.OPERATOR, "-", 1, 30),
                UnaryOp(
                    Token(TokenType.OPERATOR, "-", 1, 31),
                    Number(Token(TokenType.NUMBER, "2", 1, 32)),
                ),
            ),
        )

    def test_nested_blocks(self):
        code = "BEGIN y := 2; BEGIN a := 3 END; x := 11 END."
        ast = Parser(code).parse()
        assert ast == Block(
            [
                Assign(
                    Var(Token(TokenType.ID, "y", 1, 7)),
                    Number(Token(TokenType.NUMBER, "2", 1, 12)),
                ),
                Block(
                    [
                        Assign(
                            Var(Token(TokenType.ID, "a", 1, 21)),
                            Number(Token(TokenType.NUMBER, "3", 1, 26)),
                        )
                    ]
                ),
                Assign(
                    Var(Token(TokenType.ID, "x", 1, 33)),
                    Number(Token(TokenType.NUMBER, "11", 1, 38)),
                ),
            ]
        )

    @pytest.mark.parametrize(
        "code, expected_pos",
        [
            ("", "1:1"),
            ("BEGIN", "1:6"),
            ("BEGIN END", "1:10"),
            ("x := 1.", "1:1"),
            ("BEGIN END. x := 1", "1:12"),
            ("BEGIN x := 1\n  y := 2\nEND.", "2:3"),
            ("BEGIN x := END.", "1:12"),
            ("BEGIN x := (1 + 2 END.", "1:19"),
            ("BEGIN x 1 END.", "1:9"),
            ("BEGIN x := y := 1 END.", "1:14"),
        ],
    )
    def test_syntax_errors(self, code, expected_pos):
        with pytest.raises(ParserError) as exc_info:
            Parser(code).parse()

        assert str(exc_info.value).startswith(f"{expected_pos}: syntax:")
