import struct
import pytest

from collector.config import AUTH_KEY, SERVER1_SPEC, SERVER2_SPEC
from collector.protocol import (
    HandshakeError,
    handshake,
    parse_packet,
    recv_exact,
    verify_checksum,
)


class FakeSocket:
    def __init__(self, chunks):
        self._chunks = list(chunks)
        self.sent = bytearray()

    def sendall(self, data):
        self.sent.extend(data)

    def recv(self, bufsize):
        if not self._chunks:
            return b""
        chunk = self._chunks.pop(0)
        if len(chunk) <= bufsize:
            return chunk
        self._chunks.insert(0, chunk[bufsize:])
        return chunk[:bufsize]


def build_packet(spec, *values, corrupt_checksum=False):
    body = struct.pack(spec.struct_format, *values)
    checksum = (sum(body) + int(corrupt_checksum)) % 256
    return body + bytes([checksum])


class TestProtocol:
    def test_specs_and_recv_exact(self):
        assert (SERVER1_SPEC.struct_format, SERVER1_SPEC.packet_size) == (">Qfh", 15)
        assert (SERVER2_SPEC.struct_format, SERVER2_SPEC.packet_size) == (">Qiii", 21)

        assert recv_exact(FakeSocket([b"abcdef"]), 6) == b"abcdef"
        sock = FakeSocket([b"ab", b"c", b"def", b"EXTRA"])
        assert recv_exact(sock, 6) == b"abcdef"
        assert recv_exact(sock, 5) == b"EXTRA"
        assert recv_exact(FakeSocket([b"ab", b"c", b""]), 6) == b"abc"
        assert recv_exact(FakeSocket([]), 6) == b""
        assert recv_exact(FakeSocket([b"abc"]), 0) == b""

    def test_handshake(self):
        sock = FakeSocket([b"gra", b"nt", b"ed"])
        handshake(sock)
        assert bytes(sock.sent) == AUTH_KEY

        for bad_chunks in ([b"denied!"], [b"gran"], []):
            with pytest.raises(HandshakeError):
                handshake(FakeSocket(bad_chunks))

    def test_verify_checksum_and_parse(self):
        pkt1 = build_packet(SERVER1_SPEC, 1765358400123456, 21.37, 1043)
        bad1 = build_packet(SERVER1_SPEC, 1765358400123456, 21.37, 1043, corrupt_checksum=True)
        pkt2 = build_packet(SERVER2_SPEC, 1765358400999999, -120, 0, 9810)

        assert verify_checksum(pkt1) is True
        assert verify_checksum(bad1) is False
        assert verify_checksum(b"") is False
        assert verify_checksum(b"\x00") is False

        ts, temp, press = parse_packet(pkt1, SERVER1_SPEC)
        assert (ts, press) == (1765358400123456, 1043)
        assert temp == pytest.approx(21.37, rel=1e-6)
        assert parse_packet(pkt2, SERVER2_SPEC) == (1765358400999999, -120, 0, 9810)

        assert parse_packet(pkt1[:-1], SERVER1_SPEC) is None
        assert parse_packet(pkt1 + b"\x00", SERVER1_SPEC) is None
        assert parse_packet(pkt1, SERVER2_SPEC) is None
        assert parse_packet(bad1, SERVER1_SPEC) is None
