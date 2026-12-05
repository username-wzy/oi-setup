"""Minimal loopback-only WebSocket/CDP client, with masked client frames."""
import base64
import hashlib
import json
import os
import socket
import struct
import urllib.parse


class CDP:
    def __init__(self, url):
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != 'ws' or parsed.hostname not in ('127.0.0.1', 'localhost'):
            raise ValueError('Only local browser debugging connections are supported')
        self.socket = socket.create_connection((parsed.hostname, parsed.port), timeout=20)
        key = base64.b64encode(os.urandom(16)).decode()
        request = ('GET ' + parsed.path + ('?' + parsed.query if parsed.query else '') + ' HTTP/1.1\r\n'
                   + 'Host: ' + parsed.netloc + '\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                   + 'Sec-WebSocket-Key: ' + key + '\r\nSec-WebSocket-Version: 13\r\n\r\n')
        self.socket.sendall(request.encode())
        header = b''
        while not header.endswith(b'\r\n\r\n'):
            header += self._read(1)
            if len(header) > 65536:
                raise RuntimeError('Invalid WebSocket handshake')
        expected = base64.b64encode(hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest())
        if b' 101 ' not in header.split(b'\r\n')[0] or expected.lower() not in header.lower():
            raise RuntimeError('Browser rejected WebSocket handshake')
        self.sequence = 0

    def _read(self, n):
        data = b''
        while len(data) < n:
            part = self.socket.recv(n - len(data))
            if not part:
                raise EOFError('Browser connection closed')
            data += part
        return data

    def _send(self, payload, opcode=1):
        data = payload.encode() if isinstance(payload, str) else payload
        n = len(data)
        header = bytes([0x80 | opcode])
        header += bytes([0x80 | n]) if n < 126 else (b'\xfe' + struct.pack('!H', n) if n < 65536 else b'\xff' + struct.pack('!Q', n))
        mask = os.urandom(4)
        self.socket.sendall(header + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _receive(self):
        fragments = []
        while True:
            first, second = self._read(2)
            n = second & 127
            if n == 126:
                n = struct.unpack('!H', self._read(2))[0]
            elif n == 127:
                n = struct.unpack('!Q', self._read(8))[0]
            if n > 64 * 1024 * 1024:
                raise RuntimeError('Excessive browser response')
            mask = self._read(4) if second & 128 else None
            data = self._read(n)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            opcode = first & 15
            if opcode == 8:
                raise EOFError('Browser closed WebSocket')
            if opcode == 9:
                self._send(data, 10)
                continue
            if opcode == 10:
                continue
            fragments.append(data)
            if first & 128:
                return json.loads(b''.join(fragments))

    def call(self, method, params=None, session=None):
        self.sequence += 1
        message = {'id': self.sequence, 'method': method, 'params': params or {}}
        if session:
            message['sessionId'] = session
        self._send(json.dumps(message))
        while True:
            response = self._receive()
            if response.get('id') == self.sequence:
                if 'error' in response:
                    raise RuntimeError(method + ': ' + response['error'].get('message', 'CDP error'))
                return response.get('result', {})

    def close(self):
        self.socket.close()
