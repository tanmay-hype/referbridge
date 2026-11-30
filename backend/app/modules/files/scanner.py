from __future__ import annotations

import asyncio
import struct
from typing import Protocol


class MalwareScanner(Protocol):
    async def scan(self, payload: bytes) -> bool: ...


class ScannerUnavailable(Exception):
    pass


class ClamAVScanner:
    def __init__(self, host: str, port: int, *, timeout_seconds: float = 30) -> None:
        self.host = host
        self.port = port
        self.timeout_seconds = timeout_seconds

    async def scan(self, payload: bytes) -> bool:
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port),
                timeout=self.timeout_seconds,
            )
        except (OSError, TimeoutError) as exc:
            raise ScannerUnavailable from exc

        try:
            writer.write(b"zINSTREAM\0")
            for offset in range(0, len(payload), 64 * 1024):
                chunk = payload[offset : offset + 64 * 1024]
                writer.write(struct.pack("!I", len(chunk)))
                writer.write(chunk)
            writer.write(b"\0\0\0\0")
            await asyncio.wait_for(writer.drain(), timeout=self.timeout_seconds)
            response = await asyncio.wait_for(
                reader.readuntil(b"\0"), timeout=self.timeout_seconds
            )
        except (OSError, TimeoutError, asyncio.IncompleteReadError) as exc:
            raise ScannerUnavailable from exc
        finally:
            writer.close()
            await writer.wait_closed()

        if response.endswith(b"OK\0"):
            return True
        if response.endswith(b"FOUND\0"):
            return False
        raise ScannerUnavailable("ClamAV returned an unexpected response")
