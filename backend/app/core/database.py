from __future__ import annotations

import ssl


def postgres_ssl_context() -> ssl.SSLContext:
    return ssl.create_default_context()
