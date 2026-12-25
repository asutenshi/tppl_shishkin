import argparse
import math
import os
import sys

from .config import (
    DEFAULT_CONNECTIONS_PER_SERVER,
    DEFAULT_DURATION,
    DEFAULT_SERVERS,
    HOST_ENV_VAR,
    MAX_CONNECTIONS_PER_SERVER,
)
from .runner import collect, format_summary
from .storage import clean_csv_outliers


def _non_negative_float(value):
    try:
        parsed = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid float value: {value!r}") from exc
    if not math.isfinite(parsed) or parsed < 0:
        raise argparse.ArgumentTypeError("duration must be a non-negative finite number")
    return parsed


def _connections_count(value):
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid int value: {value!r}") from exc
    if not (1 <= parsed <= MAX_CONNECTIONS_PER_SERVER):
        raise argparse.ArgumentTypeError(
            f"connections must be between 1 and {MAX_CONNECTIONS_PER_SERVER}"
        )
    return parsed


def _non_empty_str(value):
    if not value:
        raise argparse.ArgumentTypeError("host must be non-empty")
    return value


# иишка посоветовала попробовать стандартную библиотеку для парсинга аргументов
def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description=(
            "Collect binary sensor measurements from server1 (temperature/pressure) "
            "and server2 (3-axis acceleration) in parallel and stream valid unique "
            "records to temp_pressure.csv and accel.csv."
        ),
    )
    parser.add_argument(
        "--host",
        type=_non_empty_str,
        default=None,
        help=f"sensor server host (required, or set {HOST_ENV_VAR} env var)",
    )
    parser.add_argument(
        "--duration",
        type=_non_negative_float,
        default=DEFAULT_DURATION,
        help=f"collection duration in seconds (default: {int(DEFAULT_DURATION)})",
    )
    parser.add_argument(
        "--connections",
        type=_connections_count,
        default=DEFAULT_CONNECTIONS_PER_SERVER,
        help=(
            f"TCP connections per server, 1..{MAX_CONNECTIONS_PER_SERVER} "
            f"(default: {DEFAULT_CONNECTIONS_PER_SERVER})"
        ),
    )
    parser.add_argument(
        "--clean-outliers",
        action="store_true",
        help="remove non-finite values and IQR outliers from output CSV files after collection",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    raw_args = sys.argv[1:] if argv is None else argv

    try:
        args = parser.parse_args(raw_args)
        host = args.host if args.host is not None else os.environ.get(HOST_ENV_VAR, "")
        if not host:
            parser.error(f"--host is required (or set {HOST_ENV_VAR})")
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 1

    try:
        stats = collect(
            host=host,
            duration=args.duration,
            connections_per_server=args.connections,
        )
        cleaned = {}
        if args.clean_outliers:
            for spec in DEFAULT_SERVERS:
                cleaned[spec.csv_filename] = clean_csv_outliers(spec.csv_filename)
    except OSError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    print(format_summary(stats))
    for filename, cstats in cleaned.items():
        print(f"cleaned {filename}: removed={cstats.removed}, kept={cstats.kept}")
    return 0
