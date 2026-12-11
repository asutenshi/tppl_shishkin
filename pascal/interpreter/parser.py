from .token import Token, TokenType
from .lexer import Lexer
from .nodes import BinOp, Node, Number, UnaryOp, Var, Assign, Block, NoOp, Print
from .errors import ParserError


class Parser():

    def __init__(self, text) -> None:
        self._text = text
        self._lexer = Lexer(text)
        self._tokens = []
        self._pos = 0
        self._current_token: Token | None = None


    def _tokenize(self):
        _tokens = self._lexer.tokenize()

        return _tokens


    def _advance(self):
        if self._pos < len(self._tokens) - 1:
            self._pos += 1
            self._current_token = self._tokens[self._pos]


    def check_token(self, type_: TokenType):
        if self._current_token.type_ != type_:
            raise ParserError(self._current_token.line, self._current_token.col,
                      f"expected {type_.name}, got {self._current_token.type_.name}")

        self._advance()


    def factor(self) -> Node:
        token = self._current_token

        if token.type_ == TokenType.ID:
            return self.variable()

        if token.type_ ==  TokenType.NUMBER:
            self.check_token(TokenType.NUMBER)
            
            return Number(token)

        if token.type_ == TokenType.OPERATOR and token.value in ("+", "-"):
            self.check_token(TokenType.OPERATOR)
            
            return UnaryOp(token, self.factor())

        if token.type_ == TokenType.LPAREN:
            self.check_token(TokenType.LPAREN)
            result = self.expr()
            self.check_token(TokenType.RPAREN)
            
            return result

        raise ParserError(self._current_token.line, self._current_token.col, "invalid factor")


    def term(self) -> Node:
        result = self.factor()

        while (self._current_token.type_ == TokenType.OPERATOR and
            self._current_token.value in ("*", "/", "%")):
                token = self._current_token
                self.check_token(TokenType.OPERATOR)
                result = BinOp(result, token, self.factor())

        return result
    

    def expr(self) -> Node:
        result = self.term()
        
        while (self._current_token.type_ == TokenType.OPERATOR and 
            self._current_token.value in ("+", "-")):
                token = self._current_token
                self.check_token(TokenType.OPERATOR)
                result = BinOp(result, token, self.term())

        return result


    def variable(self) -> Var:
        token = self._current_token
        self.check_token(TokenType.ID)

        return Var(token)


    def assignment(self) -> Node:
        var = self.variable()

        self.check_token(TokenType.ASSIGN)

        expr = self.expr()

        return Assign(var, expr)


    def print(self) -> Node:
        expr = self.expr()

        return Print(expr)


    def statement(self) -> Node:
        token = self._current_token

        if token.type_ == TokenType.BEGIN:
            return self.complex_statement()

        if token.type_ == TokenType.ID:
            return self.assignment()

        if token.type_ == TokenType.PRINT:
            return self.expr()

        return NoOp()


    def statement_list(self) -> list[Node]:
        statements: list[Node] = [self.statement()]

        while self._current_token.type_ == TokenType.SEMI:
            self.check_token(TokenType.SEMI)
            statement = self.statement()
            statements.append(statement)
            
        return statements

    def complex_statement(self) -> Node:
        self.check_token(TokenType.BEGIN)

        statement_list = self.statement_list()

        self.check_token(TokenType.END)

        return Block(statement_list)


    def program(self) -> Node:
        result = self.complex_statement()

        self.check_token(TokenType.DOT)
        
        return result


    def parse(self) -> Node:
        self._tokens = self._tokenize()
        self._pos = 0
        self._current_token = self._tokens[0]
        
        result = self.program()

        self.check_token(TokenType.EOF)

        return result


    