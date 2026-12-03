class InterpreterError(Exception):
    category = "interpreter"
    
    def __init__(self, line, col, message) -> None:
        self._line = line
        self._col = col
        self._message = message
        super().__init__(f"{line}:{col}: {self.category}: {message}")


class LexicalError(InterpreterError):
    category = "lexical"


class ParserError(InterpreterError):
    category = "syntax"


class RuntimeError(InterpreterError):
    category = "runtime"