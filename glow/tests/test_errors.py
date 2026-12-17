import pytest

from interpreter.errors import (
    DeviceError,
    InterpreterError,
    LexicalError,
    ParserError,
    RuntimeError as GlowRuntimeError,
    SemanticError,
    SemanticErrorList,
)


class TestErrors:
    def test_error_formatting(self):
        for exc_cls, cat in [
            (InterpreterError, "interpreter"),
            (LexicalError, "lexical"),
            (ParserError, "syntax"),
            (GlowRuntimeError, "runtime"),
            (SemanticError, "semantic"),
        ]:
            assert str(exc_cls(2, 5, "boom")) == f"2:5: {cat}: boom"

        err1 = SemanticError(2, 5, "bad index")
        err2 = SemanticError(2, 18, "bad brightness")
        group = SemanticErrorList([err1, err2])
        assert group.errors == [err1, err2]
        assert str(group) == "2:5: semantic: bad index\n2:18: semantic: bad brightness"
        assert str(DeviceError("timeout")) == "timeout"
