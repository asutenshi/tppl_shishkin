from .errors import LexicalError
from .token import Token, TokenType


class Lexer():
    operators = {"+", "-", "*", "/", ":", "%"}
    
    keywords = {
        "begin": TokenType.BEGIN,
        "end": TokenType.END,
        "print": TokenType.PRINT
    }
    
    separators = {
        "(": TokenType.LPAREN,
        ")": TokenType.RPAREN,
        ".": TokenType.DOT,
        ";": TokenType.SEMI
    }

    def __init__(self, text) -> None:
        self.text = text
        self.len = len(text)
        self.col = 1
        self.line = 1
        self.pos = 0


    def peek(self, offset=0):
        return self.text[self.pos + offset] if self.pos + offset < self.len else ""


    def advance(self):
        c = self.text[self.pos]

        if c == "\n":
            self.line +=1
            self.col = 0
            
        self.col += 1
        self.pos += 1
        
        return c


    def read_while(self, pred):
        start = self.pos
        while self.peek() and pred(self.peek()):
            self.advance()
            
        return self.text[start:self.pos]


    def read_word(self):
        start_line, start_col = self.line, self.col
        token = self.read_while(lambda c: c.isalnum() or c == "_")

        token_type = self.keywords.get(token.lower(), TokenType.ID)
        return Token(token_type, token, start_line, start_col)

        
        
    def read_number(self):
        start_line, start_col = self.line, self.col
        token = self.read_while(lambda c: c.isdigit())

        if self.peek() == "." and self.peek(1).isdigit():
            token += self.advance()
            token += self.read_while(lambda c: c.isdigit())

        return Token(TokenType.NUMBER, token, start_line, start_col)
        

    def read_op(self):
        start_line, start_col = self.line, self.col
        token = self.advance()
        token_type = TokenType.OPERATOR

        if token == ":":
            if self.peek() == "=":
                token += self.advance()
                token_type = TokenType.ASSIGN
            else:
                raise LexicalError(start_line, start_col, "expected '=' after ':'")

        
        return Token(token_type, token, start_line, start_col)


    def read_sep(self):
        start_line, start_col = self.line, self.col
        token = self.advance()

        return Token(self.separators[token], token, start_line, start_col)
        

    def tokens(self):
        while self.peek():
            c = self.peek()

            if c.isspace():
                self.advance()
                
            elif c.isdigit():
                yield self.read_number()

            elif c.isalpha() or c == "_":
                yield self.read_word()

            elif c in self.operators:
                yield self.read_op()

            elif c in self.separators:
                yield self.read_sep()

            else:
                raise LexicalError(self.line, self.col, f"unexpected character '{c}'")

        yield Token(TokenType.EOF, "", self.line, self.col)


    def tokenize(self):
        return list(self.tokens())