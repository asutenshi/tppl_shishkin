from dataclasses import dataclass
from enum import Enum, auto

class TokenType(Enum):
    BEGIN = auto()
    END = auto()
    ID = auto()
    NUMBER = auto()
    OPERATOR = auto()
    ASSIGN = auto()
    SEMI = auto()
    LPAREN = auto()
    RPAREN = auto()
    DOT = auto()
    EOF = auto()
    PRINT = auto()


@dataclass(frozen=True) # python автоматически создаст init, repr и eq
class Token:
    type_: TokenType
    value: str
    line: int
    col: int
