from dataclasses import dataclass
import sys

from .device import DEFAULT_BAUDRATE, DEFAULT_STARTUP_WAIT, DeviceBackend
from .errors import DeviceError, InterpreterError, SemanticErrorList
from .interpreter import DEVICE_LED_COUNT, Interpreter, SimulationBackend


USAGE_MESSAGE = (
    "usage: python main.py <file> [--device <port>] [--device-leds <count>] "
    "[--baud <rate>] [--startup-wait <seconds>]"
)
HELP_MESSAGE = f"""{USAGE_MESSAGE}

Interpret a Glow LED program from <file>.
Without --device, runs in simulation mode and prints the execution trace
with virtual timestamps and total time.
With --device <port>, sends LED frames to the serial device in real time:
  --device-leds <count>    frame LED count (default: {DEVICE_LED_COUNT})
  --baud <rate>            serial baudrate (default: {DEFAULT_BAUDRATE})
  --startup-wait <seconds> timeout waiting for device READY after port open (default: {DEFAULT_STARTUP_WAIT})

On an error prints
  <file>:<line>:<col>: <category>: <message>
where <category> is lexical, syntax, semantic, or runtime, and exits with code 1."""


@dataclass
class CliArgs:
    file_name: str
    device_port: str | None = None
    device_leds: int = DEVICE_LED_COUNT
    baudrate: int = DEFAULT_BAUDRATE
    startup_wait: float = DEFAULT_STARTUP_WAIT


def parse_args(argv):
    file_name = None
    device_port = None
    device_leds = None
    baudrate = None
    startup_wait = None
    i = 1

    while i < len(argv):
        arg = argv[i]
        if arg == "--device":
            if device_port is not None or i + 1 >= len(argv):
                return None
            device_port = argv[i + 1]
            i += 2
        elif arg == "--device-leds":
            if device_leds is not None or i + 1 >= len(argv):
                return None
            try:
                count = int(argv[i + 1])
            except ValueError:
                return None
            if count <= 0:
                return None
            device_leds = count
            i += 2
        elif arg == "--baud":
            if baudrate is not None or i + 1 >= len(argv):
                return None
            try:
                rate = int(argv[i + 1])
            except ValueError:
                return None
            if rate <= 0:
                return None
            baudrate = rate
            i += 2
        elif arg == "--startup-wait":
            if startup_wait is not None or i + 1 >= len(argv):
                return None
            try:
                wait = float(argv[i + 1])
            except ValueError:
                return None
            if wait < 0:
                return None
            startup_wait = wait
            i += 2
        elif arg.startswith("-"):
            return None
        else:
            if file_name is not None:
                return None
            file_name = arg
            i += 1

    if file_name is None:
        return None

    return CliArgs(
        file_name=file_name,
        device_port=device_port,
        device_leds=DEVICE_LED_COUNT if device_leds is None else device_leds,
        baudrate=DEFAULT_BAUDRATE if baudrate is None else baudrate,
        startup_wait=DEFAULT_STARTUP_WAIT if startup_wait is None else startup_wait,
    )


def main():
    if len(sys.argv) < 2:
        print(HELP_MESSAGE, file=sys.stderr)
        return 1

    if sys.argv[1] in ("-h", "--help"):
        print(HELP_MESSAGE)
        return 0

    args = parse_args(sys.argv)
    if args is None:
        print(USAGE_MESSAGE, file=sys.stderr)
        return 1

    try:
        with open(args.file_name, "r", encoding="utf-8") as file:
            text = file.read()
    except (OSError, UnicodeDecodeError) as e:
        print(e, file=sys.stderr)
        return 1

    try:
        if args.device_port is None:
            backend = SimulationBackend(led_count=args.device_leds)
            result = Interpreter(text, backend=backend).eval()
            for line in result.trace:
                print(line)
            print(f"Total time: {result.total_time_ms}ms")
        else:
            with DeviceBackend(
                args.device_port,
                baudrate=args.baudrate,
                startup_wait=args.startup_wait,
                led_count=args.device_leds,
            ) as backend:
                result = Interpreter(text, backend=backend).eval()
            print(f"Sent {len(result.frames)} frames (total time: {result.total_time_ms}ms)")
        return 0

    except InterpreterError as ie:
        print(f"{args.file_name}:{ie}", file=sys.stderr)
        return 1

    except SemanticErrorList as sel:
        for err in sel.errors:
            print(f"{args.file_name}:{err}", file=sys.stderr)
        return 1

    except DeviceError as de:
        print(f"device: {de}", file=sys.stderr)
        return 1
