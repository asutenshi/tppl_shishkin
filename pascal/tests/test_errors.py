import pytest
from interpreter.errors import InterpreterError, RuntimeError, ParserError, LexicalError

class TestErrors():
    @pytest.mark.parametrize(
        "exc_cls, expected_cat",
       [
           (InterpreterError, "interpreter"),
           (LexicalError, "lexical"),
           (ParserError, "syntax"),
           (RuntimeError, "runtime")
       ] 
    )
    def test_interpreter_errors(self, exc_cls, expected_cat):
        with pytest.raises(InterpreterError) as exc_info:
            raise exc_cls(0, 0, "...")

        assert str(exc_info.value) == f"0:0: {expected_cat}: ..."