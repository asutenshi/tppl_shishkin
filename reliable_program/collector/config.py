from dataclasses import dataclass
import struct


HOST_ENV_VAR = "SENSOR_HOST"
DEFAULT_DURATION = 60.0
DEFAULT_CONNECTIONS_PER_SERVER = 4
MAX_CONNECTIONS_PER_SERVER = 4

DEFAULT_CONNECT_TIMEOUT = 3.0
DEFAULT_IO_TIMEOUT = 1.0
DEFAULT_BACKOFF_INITIAL = 0.2
DEFAULT_BACKOFF_MAX = 2.0
DEFAULT_IQR_MULTIPLIER = 1.5

AUTH_KEY = b"isu_pt"
AUTH_RESPONSE = b"granted"
GET_COMMAND = b"get"


@dataclass(frozen=True)
class ServerSpec:
    name: str
    port: int
    payload_format: str
    csv_filename: str
    csv_headers: tuple[str, ...]

    @property
    def struct_format(self):
        # 8 байт big-endian timestamp_us (>Q) + формат полей датчика
        return ">Q" + self.payload_format.lstrip(">")

    @property
    def packet_size(self):
        # timestamp + данные измерения + 1 байт контрольной суммы
        return struct.calcsize(self.struct_format) + 1


SERVER1_SPEC = ServerSpec(
    name="server1",
    port=5123,
    payload_format=">fh",
    csv_filename="temp_pressure.csv",
    csv_headers=("timestamp_us", "temperature", "pressure"),
)

SERVER2_SPEC = ServerSpec(
    name="server2",
    port=5124,
    payload_format=">iii",
    csv_filename="accel.csv",
    csv_headers=("timestamp_us", "x", "y", "z"),
)

DEFAULT_SERVERS = (SERVER1_SPEC, SERVER2_SPEC)
