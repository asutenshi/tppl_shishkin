from dataclasses import dataclass
from .token import Token

class Node:
    pass


@dataclass(frozen=True)
class Number(Node):
    token: Token


@dataclass(frozen=True)
class BinOp(Node):
    left: Node
    op: Token
    right: Node


@dataclass(frozen=True)
class UnaryOp(Node):
    op: Token
    operand: Node


@dataclass(frozen=True)
class Block(Node):
    statements: list[Node]
 

@dataclass(frozen=True)
class Var(Node):
    token: Token   


@dataclass(frozen=True)
class Assign(Node):
    var: Var
    expr: Node


@dataclass(frozen=True)
class NoOp(Node):
    pass


@dataclass(frozen=True)
class Print(Node):
    expr: Node