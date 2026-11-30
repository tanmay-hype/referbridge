import ssl

from app.core.database import postgres_ssl_context


def test_postgres_ssl_context_verifies_certificates_and_hostnames() -> None:
    context = postgres_ssl_context()

    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname
