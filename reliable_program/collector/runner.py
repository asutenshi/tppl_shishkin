from contextlib import ExitStack
import threading
import time

from .config import (
    DEFAULT_CONNECT_TIMEOUT,
    DEFAULT_CONNECTIONS_PER_SERVER,
    DEFAULT_DURATION,
    DEFAULT_IO_TIMEOUT,
    DEFAULT_SERVERS,
    MAX_CONNECTIONS_PER_SERVER,
)
from .storage import ServerStorage
from .worker import ConnectionWorker


def format_summary(stats, servers=DEFAULT_SERVERS):
    lines = []
    for spec in servers:
        s = stats[spec.name]
        lines.append(
            f"{spec.name}: received={s.received}, valid={s.valid}, saved={s.saved}"
        )
    return "\n".join(lines)


def collect(
    host,
    duration=DEFAULT_DURATION,
    servers=DEFAULT_SERVERS,
    connections_per_server=DEFAULT_CONNECTIONS_PER_SERVER,
    output_dir=".",
    connect_timeout=DEFAULT_CONNECT_TIMEOUT,
    io_timeout=DEFAULT_IO_TIMEOUT,
    stop_event=None,
):
    if not host:
        raise ValueError("host must be non-empty")
    if duration < 0:
        raise ValueError("duration must be non-negative")
    if not (1 <= connections_per_server <= MAX_CONNECTIONS_PER_SERVER):
        raise ValueError(
            f"connections_per_server must be between 1 and {MAX_CONNECTIONS_PER_SERVER}"
        )

    stop = stop_event if stop_event is not None else threading.Event()
    deadline = time.monotonic() + duration

    with ExitStack() as stack:
        storages = {}
        threads = []

        for spec in servers:
            storage = stack.enter_context(ServerStorage(spec, output_dir=output_dir))
            storages[spec.name] = storage

            for i in range(connections_per_server):
                worker = ConnectionWorker(
                    host=host,
                    spec=spec,
                    storage=storage,
                    deadline=deadline,
                    stop_event=stop,
                    connect_timeout=connect_timeout,
                    io_timeout=io_timeout,
                )
                thread = threading.Thread(
                    target=worker.run,
                    name=f"{spec.name}-conn-{i + 1}",
                )
                threads.append(thread)

        for thread in threads:
            thread.start()

        try:
            while any(thread.is_alive() for thread in threads):
                for thread in threads:
                    thread.join(timeout=0.1)
        except KeyboardInterrupt:
            stop.set()
        finally:
            # Дожидаемся завершения всех потоков ДО выхода из ExitStack,
            # чтобы никто не писал в CSV в момент закрытия файлов.
            for thread in threads:
                thread.join()

        return {
            spec.name: storages[spec.name].snapshot_stats()
            for spec in servers
        }
