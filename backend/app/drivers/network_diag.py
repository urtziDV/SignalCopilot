import asyncio
import time
from typing import Any
from urllib.parse import urlparse


def extract_host_port(host: str, port: int, endpoint_url: str = "", driver_type: str = "mock") -> tuple[str, int]:
    if driver_type == "opcua" and endpoint_url:
        parsed = urlparse(endpoint_url if "://" in endpoint_url else f"opc.tcp://{endpoint_url}")
        return parsed.hostname or host, parsed.port or port or 4840
    if driver_type == "siemens_s7":
        return host, port or 102
    if driver_type in ("omron_cip", "rockwell_logix"):
        return host, port or 44818
    return host, port


async def check_tcp_port(host: str, port: int, timeout_sec: float = 2.0) -> dict[str, Any]:
    t0 = time.monotonic()
    try:
        conn = asyncio.open_connection(host, port)
        _reader, writer = await asyncio.wait_for(conn, timeout=timeout_sec)
        latency_ms = round((time.monotonic() - t0) * 1000.0, 2)
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
        return {
            "reachable": True,
            "host": host,
            "port": port,
            "latency_ms": latency_ms,
            "error": None,
        }
    except asyncio.TimeoutError:
        return {
            "reachable": False,
            "host": host,
            "port": port,
            "latency_ms": round((time.monotonic() - t0) * 1000.0, 2),
            "error": f"Timeout ({timeout_sec}s) conectando a {host}:{port}",
        }
    except OSError as exc:
        return {
            "reachable": False,
            "host": host,
            "port": port,
            "latency_ms": round((time.monotonic() - t0) * 1000.0, 2),
            "error": str(exc),
        }
