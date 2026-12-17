from .errors import LexicalError
from .token import Token, TokenType


class Lexer():
    keywords = {
        "leds": TokenType.LEDS,
        "set": TokenType.SET,
        "color": TokenType.COLOR,
        "brightness": TokenType.BRIGHTNESS,
        "on": TokenType.ON,
        "off": TokenType.OFF,
        "wait": TokenType.WAIT,
        "repeat": TokenType.REPEAT,
        "all": TokenType.ALL,
        "ms": TokenType.TIME_UNIT,
        "s": TokenType.TIME_UNIT,
    }
    
    separators = {
        "{": TokenType.LBRACE,
        "}": TokenType.RBRACE,
        ";": TokenType.SEMI,
        "%": TokenType.PERCENT
    }

    def __init__(self, text):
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

        if token not in self.keywords:
            raise LexicalError(start_line, start_col, f"unexpected word '{token}'")

        return Token(self.keywords[token], token, start_line, start_col)

        
        
    def read_number(self):
        start_line, start_col = self.line, self.col
        token = self.read_while(lambda c: c.isdigit())

        return Token(TokenType.NUMBER, token, start_line, start_col)
        

    def read_sep(self):
        start_line, start_col = self.line, self.col
        token = self.advance()

        return Token(self.separators[token], token, start_line, start_col)


    def read_color_literal(self):
        start_line, start_col = self.line, self.col
        token = self.advance()
        token += self.read_while(lambda c: c.isalnum() or c == "_")

        if len(token) == 7 and all(c.lower() in "0123456789abcdef" for c in token[1:]):
            return Token(TokenType.COLOR_LITERAL, token, start_line, start_col)

        raise LexicalError(start_line, start_col, f"wrong color literal '{token}'")


    def read_comment(self):
        self.read_while(lambda c: c != "\n")
        

    def tokens(self):
        while self.peek():
            c = self.peek()

            if c.isspace():
                self.advance()
                
            elif c.isdigit():
                yield self.read_number()

            elif c.isalpha() or c == "_":
                yield self.read_word()

            elif c == "#":
                yield self.read_color_literal()

            elif c in self.separators:
                yield self.read_sep()
            
            elif c == "/" and self.peek(1) == "/":
                self.read_comment()

            else:
                raise LexicalError(self.line, self.col, f"unexpected character '{c}'")

        yield Token(TokenType.EOF, "", self.line, self.col)


    def tokenize(self):
        return list(self.tokens())
