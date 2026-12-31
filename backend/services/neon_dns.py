import ipaddress
import json
import logging
import socket
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from psycopg import OperationalError

logger = logging.getLogger(__name__)


def resolve_neon_ipv4(host):
    request = Request(
        "https://dns.google/resolve?" + urlencode({"name": host, "type": "A"}),
        headers={"Accept": "application/dns-json"},
    )
    with urlopen(request, timeout=8) as response:
        answer = json.load(response)
    if answer.get("Status") != 0:
        raise ValueError("DNS query failed.")
    addresses = []
    for record in answer.get("Answer", []):
        if record.get("type") == 1:
            address = ipaddress.IPv4Address(record["data"])
            if not address.is_global:
                raise ValueError("DNS returned a non-public address.")
            if str(address) not in addresses:
                addresses.append(str(address))
    if not addresses:
        raise ValueError("DNS returned no IPv4 addresses.")
    return addresses


def neon_dns_fallback(dialect, connection_record, args, params):
    host = params.get("host", "")
    if params.get("hostaddr") or not host.endswith(".neon.tech"):
        return
    try:
        socket.getaddrinfo(host, params.get("port", 5432), type=socket.SOCK_STREAM)
        return
    except socket.gaierror:
        pass
    try:
        addresses = resolve_neon_ipv4(host)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        raise OperationalError("Neon hostname resolution failed through system DNS and HTTPS DNS.") from None
    # Keep the real hostname for Neon routing and SSL. Only address lookup changes.
    fallback_params = dict(params, hostaddr=",".join(addresses), host=",".join([host] * len(addresses)))
    logger.warning("System DNS failed for Neon; using DNS-over-HTTPS fallback.")
    return dialect.loaded_dbapi.connect(*args, **fallback_params)
