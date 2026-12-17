from .token import TokenType
from .errors import SemanticError


class NodeVisitor:

    def visit(self, node):
        method_name = f"visit_{type(node).__name__.lower()}"
        visitor = getattr(self, method_name, None)

        if visitor is None:
            raise ValueError(f"no visitor for {type(node).__name__}")

        return visitor(node)


class SemanticAnalyzer(NodeVisitor):
    MAX_WAIT_MS = 3_600_000
    MAX_REPEATS = 10_000

    def __init__(self, ast):
        self.ast = ast
        self.errors = []
        self.led_count = 0

    def check_target(self, node):
        target = node.target

        if target.type_ == TokenType.ALL:
            return

        if self.led_count > 0 and not (0 <= int(target.value) < self.led_count):
            self.errors.append(
                SemanticError(
                    target.line,
                    target.col,
                    f"led index {target.value} out of range 0..{self.led_count - 1}",
                )
            )

    def visit_program(self, node):
        token = node.led_count
        count = int(token.value)

        if count <= 0:
            self.errors.append(
                SemanticError(
                    token.line,
                    token.col,
                    "led count should be greater than zero",
                )
            )

        self.led_count = count
        self.visit_node_list(node.node_list)

    def visit_node_list(self, node_list):
        for node in node_list:
            self.visit(node)

    def visit_setcolor(self, node):
        self.check_target(node)

    def visit_setbrightness(self, node):
        self.check_target(node)

        token = node.brightness
        brightness = int(token.value)

        if not (0 <= brightness <= 100):
            self.errors.append(
                SemanticError(
                    token.line,
                    token.col,
                    f"brightness {brightness}% out of range 0..100%",
                )
            )

    def visit_turnon(self, node):
        self.check_target(node)

    def visit_turnoff(self, node):
        self.check_target(node)

    def visit_wait(self, node):
        token = node.value
        duration = int(token.value)
        duration_ms = duration * 1000 if node.unit.value == "s" else duration

        if duration_ms > self.MAX_WAIT_MS:
            self.errors.append(
                SemanticError(
                    token.line,
                    token.col,
                    f"wait duration {token.value}{node.unit.value} exceeds limit of {self.MAX_WAIT_MS}ms",
                )
            )

    def visit_repeat(self, node):
        token = node.repeats
        repeats = int(token.value)

        if repeats > self.MAX_REPEATS:
            self.errors.append(
                SemanticError(
                    token.line,
                    token.col,
                    f"repeat count {repeats} exceeds limit of {self.MAX_REPEATS}",
                )
            )

        self.visit_node_list(node.node_list)

    def analyze(self):
        self.errors = []
        self.led_count = 0
        self.visit(self.ast)
        return self.errors

