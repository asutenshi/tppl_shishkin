import sys

from .device import DeviceBackend
from .errors import DeviceError, InterpreterError, SemanticErrorList
from .interpreter import Interpreter


USAGE_MESSAGE = "usage: python main.py <file> [--device <port>]"
HELP_MESSAGE = f"""{USAGE_MESSAGE}

Interpret a Glow LED program from <file>.
Without --device, runs in simulation mode and prints the execution trace
with virtual timestamps and total time.
With --device <port>, sends 8-LED frames to the serial device in real time.

On an error prints
  <file>:<line>:<col>: <category>: <message>
where <category> is lexical, syntax, semantic, or runtime, and exits with code 1."""


def parse_args(argv):
    file_name = None
    device_port = None
    i = 1

    while i < len(argv):
        arg = argv[i]
        if arg == "--device":
            if device_port is not None or i + 1 >= len(argv):
                return None, None, False
            device_port = argv[i + 1]
            i += 2
        elif arg.startswith("-"):
            return None, None, False
        else:
            if file_name is not None:
                return None, None, False
            file_name = arg
            i += 1

    if file_name is None:
        return None, None, False

    return file_name, device_port, True


def main():
    if len(sys.argv) < 2:
        print(HELP_MESSAGE, file=sys.stderr)
        return 1

    if sys.argv[1] in ("-h", "--help"):
        print(HELP_MESSAGE)
        return 0

    file_name, device_port, ok = parse_args(sys.argv)
    if not ok:
        print(USAGE_MESSAGE, file=sys.stderr)
        return 1

    try:
        with open(file_name, "r", encoding="utf-8") as file:
            text = file.read()
    except (OSError, UnicodeDecodeError) as e:
        print(e, file=sys.stderr)
        return 1

    try:
        if device_port is None:
            result = Interpreter(text).eval()
            for line in result.trace:
                print(line)
            print(f"Total time: {result.total_time_ms}ms")
        else:
            with DeviceBackend(device_port) as backend:
                result = Interpreter(text, backend=backend).eval()
            print(f"Sent {len(result.frames)} frames (total time: {result.total_time_ms}ms)")
        return 0

    except InterpreterError as ie:
        print(f"{file_name}:{ie}", file=sys.stderr)
        return 1

    except SemanticErrorList as sel:
        for err in sel.errors:
            print(f"{file_name}:{err}", file=sys.stderr)
        return 1

    except DeviceError as de:
        print(f"device: {de}", file=sys.stderr)
        return 1
