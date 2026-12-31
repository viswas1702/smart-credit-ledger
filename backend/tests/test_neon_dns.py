import io
import json
import socket
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from psycopg import OperationalError

from backend.services import neon_dns

HOST = "ep-example-pooler.us-east-1.aws.neon.tech"


def test_working_system_dns_does_not_call_https(monkeypatch):
    monkeypatch.setattr(neon_dns.socket, "getaddrinfo", Mock(return_value=[]))
    lookup = Mock()
    monkeypatch.setattr(neon_dns, "resolve_neon_ipv4", lookup)
    params = {"host": HOST, "sslmode": "verify-full"}
    neon_dns.neon_dns_fallback(None, None, [], params)
    lookup.assert_not_called()
    assert params == {"host": HOST, "sslmode": "verify-full"}


def test_dns_failure_uses_dynamic_addresses_and_preserves_ssl_and_credentials(monkeypatch):
    monkeypatch.setattr(neon_dns.socket, "getaddrinfo", Mock(side_effect=socket.gaierror()))
    monkeypatch.setattr(neon_dns, "resolve_neon_ipv4", Mock(return_value=["1.1.1.1", "1.0.0.1"]))
    params = {"host": HOST, "password": "test-secret", "sslmode": "verify-full",
              "sslrootcert": "system", "channel_binding": "require"}
    connect = Mock()
    dialect = SimpleNamespace(loaded_dbapi=SimpleNamespace(connect=connect))
    assert neon_dns.neon_dns_fallback(dialect, None, [], params) is connect.return_value
    sent = connect.call_args.kwargs
    assert sent["hostaddr"] == "1.1.1.1,1.0.0.1"
    assert sent["host"] == HOST + "," + HOST
    assert sent["sslmode"] == "verify-full"
    assert sent["channel_binding"] == "require"
    assert sent["sslrootcert"] == "system"
    assert sent["password"] == "test-secret"
    assert params["host"] == HOST
    assert "hostaddr" not in params


@pytest.mark.parametrize("params", [{"host": "localhost"}, {"host": HOST, "hostaddr": "1.1.1.1"}])
def test_other_hosts_and_explicit_addresses_are_untouched(monkeypatch, params):
    lookup = Mock()
    monkeypatch.setattr(neon_dns.socket, "getaddrinfo", lookup)
    neon_dns.neon_dns_fallback(None, None, [], params)
    lookup.assert_not_called()


@pytest.mark.parametrize("answer", [
    {"Status": 3}, {"Status": 0, "Answer": []},
    {"Status": 0, "Answer": [{"type": 1, "data": "127.0.0.1"}]},
    {"Status": 0, "Answer": [{"type": 1, "data": "invalid"}]},
])
def test_invalid_dns_answers_are_rejected(monkeypatch, answer):
    monkeypatch.setattr(neon_dns, "urlopen", lambda *args, **kwargs: io.BytesIO(json.dumps(answer).encode()))
    with pytest.raises(ValueError):
        neon_dns.resolve_neon_ipv4(HOST)


def test_lookup_sends_hostname_without_database_credentials(monkeypatch):
    def open_request(request, timeout):
        assert "name=" + HOST in request.full_url
        assert timeout == 8
        assert request.get_header("Authorization") is None
        return io.BytesIO(json.dumps({"Status": 0, "Answer": [
            {"type": 5, "data": "example.neon.tech"},
            {"type": 1, "data": "1.1.1.1"},
        ]}).encode())
    monkeypatch.setattr(neon_dns, "urlopen", open_request)
    assert neon_dns.resolve_neon_ipv4(HOST) == ["1.1.1.1"]


def test_https_failure_raises_database_error_without_changing_params(monkeypatch):
    monkeypatch.setattr(neon_dns.socket, "getaddrinfo", Mock(side_effect=socket.gaierror()))
    monkeypatch.setattr(neon_dns, "resolve_neon_ipv4", Mock(side_effect=OSError("test-secret")))
    params = {"host": HOST}
    with pytest.raises(OperationalError) as error:
        neon_dns.neon_dns_fallback(None, None, [], params)
    assert "test-secret" not in str(error.value)
    assert params == {"host": HOST}
