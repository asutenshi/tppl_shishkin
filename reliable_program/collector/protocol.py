import struct

from .config import AUTH_KEY, AUTH_RESPONSE


class ProtocolError(Exception):
    pass


class HandshakeError(ProtocolError):
    pass


def recv_exact(sock, size):
    buf = bytearray()
    n = size

    while len(buf) < size:
        resp = sock.recv(n)

        if resp == b"":
            break

        buf.extend(resp)
        n -= len(resp)

    return bytes(buf)


def handshake(sock, auth_key=AUTH_KEY, expected_response=AUTH_RESPONSE):
    sock.sendall(auth_key)
    resp = recv_exact(sock, len(expected_response))

    if resp != expected_response:
        raise HandshakeError()


def verify_checksum(packet):
    if len(packet) < 2:
        return False

    return sum(packet[:-1]) % 256 == packet[-1]


def parse_packet(packet, spec):
    if len(packet) != spec.packet_size:
        return None

    if not verify_checksum(packet):
        return None

    return struct.unpack(spec.struct_format, packet[:-1])
