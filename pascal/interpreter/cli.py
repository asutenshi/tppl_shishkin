import sys
import json

from .interpreter import Interpreter
from .errors import InterpreterError



USAGE_MESSAGE = "usage: python main.py <file>"
HELP_MESSAGE = f"""{USAGE_MESSAGE}

Interpret a simplified Pascal program from <file> and print the root scope
variables as a single-line JSON object with sorted keys:
  {{"x": 17, "y": 11.0}}

On an error prints
  <file>:<line>:<col>: <category>: <message>
where <category> is lexical, syntax, or runtime, and exits with code 1."""


def main():
    if len(sys.argv) < 2:
        print(HELP_MESSAGE, file=sys.stderr)
        return 1
    elif len(sys.argv) > 2:
        print(USAGE_MESSAGE, file=sys.stderr)
        return 1
    else:
        file_name = sys.argv[1]

        try:
            with open(file_name, "r", encoding="utf-8") as file:
                text = file.read()
                interpreter = Interpreter(text)

                try:
                    result = interpreter.eval()
                    
                    print(json.dumps(result, sort_keys=True))
                    return 0
                        
                except InterpreterError as ie:
                    exception_message = f"{file_name}:{ie}"

                    print(exception_message, file=sys.stderr)
                    return 1
                    
        except (OSError, UnicodeDecodeError) as e:
            print(e, file=sys.stderr)
            return 1