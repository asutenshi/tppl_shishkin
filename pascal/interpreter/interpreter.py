from .nodes import BinOp, Node, Number, Print, UnaryOp, Var, Assign, Block, NoOp
from .parser import Parser
from .errors import RuntimeError


class NodeVisitor():

    def visit(self, node: Node):
        method_name = f"visit_{type(node).__name__.lower()}"
        visitor = getattr(self, method_name, None)

        if visitor is None:
            raise ValueError(f"no visitor for {type(node).__name__}")

        return visitor(node)

    
class Interpreter(NodeVisitor):

    def __init__(self, text: str) -> None:
        self.parser = Parser(text)
        self._scopes: list[dict[str, int | float]] = []


    def visit_number(self, node: Number) -> int | float:
        value = node.token.value
        return float(value) if "." in value else int(value)
 

    def visit_unaryop(self, node: UnaryOp) -> int | float:
        value = self.visit(node.operand)

        if node.op.value == "-":
            return -value

        if node.op.value == "+":
            return value

        raise ValueError(f"invalid unary operator {node.op.value!r}")       


    def visit_binop(self, node: BinOp) -> int | float:
        left = self.visit(node.left)
        right = self.visit(node.right)

        match node.op.value:
            case "+":
                return left + right
            case "-":
                return left - right
            case "%":
                return left % right
            case "*":
                return left * right
            case "/":
                if right == 0:
                    raise RuntimeError(node.op.line, node.op.col, "division by zero")

                return left / right
            case _:
                raise RuntimeError(node.op.line, node.op.col, f"invalid operator {node.op.value!r}")


    def visit_var(self, node: Var) -> int | float:
        name = node.token.value
        
        for scope in reversed(self._scopes):
            if name in scope:
                return scope[name]
                
        raise RuntimeError(node.token.line, node.token.col, f"undefined variable '{name}'")


    def visit_assign(self, node: Assign) -> None:
        result = self.visit(node.expr)
        name = node.var.token.value

        for scope in reversed(self._scopes):
            if name in scope:
                scope[name] = result
                return

        self._scopes[-1][name] = result


    def visit_block(self, node: Block) -> dict[str, int | float]:
        self._scopes.append({})
        
        for statement in node.statements:
            self.visit(statement)

        return self._scopes.pop()


    def visit_print(self, node: Print) -> None:
        print("aboba")


    def visit_noop(self, node: NoOp) -> None:
        pass


    def eval(self) -> dict[str, int | float]:
        return self.visit(self.parser.parse())