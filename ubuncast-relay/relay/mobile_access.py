"""Mobile publishing policy, including explicit trust for HTTP reverse proxies."""

import ipaddress
import re
from urllib.parse import urlsplit


PRIVATE_NETWORKS = tuple(ipaddress.ip_network(value) for value in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10",
    "127.0.0.0/8", "169.254.0.0/16", "fc00::/7", "fe80::/10", "::1/128"))


def networks(text):
    parts = [part for part in re.split(r"[\s,]+", text.strip()) if part]
    if len(parts) > 64:
        raise ValueError("Use at most 64 mobile addresses / networks.")
    try:
        return tuple(ipaddress.ip_network(part, strict=False) for part in parts)
    except ValueError:
        raise ValueError("Use IP addresses or CIDR networks, such as 192.168.1.0/24 or fd00::/8.") from None


def address(value):
    try:
        result = ipaddress.ip_address(value)
    except ValueError:
        raise PermissionError("The mobile client's IP address could not be verified.") from None
    return result.ipv4_mapped if isinstance(result, ipaddress.IPv6Address) and result.ipv4_mapped else result


def matches(ip, ranges):
    return any(ip.version == network.version and ip in network for network in ranges)


def check_address(settings, value):
    if not settings["enabled"]:
        raise PermissionError("Mobile publishing is disabled in the relay dashboard.")
    ip = address(value)
    private = matches(ip, PRIVATE_NETWORKS)
    mode = settings["network_mode"]
    allowed = networks(settings["allowed_networks"])
    if (mode == "private" and not private or mode == "public" and (private or not ip.is_global)
            or mode == "allowlist" and not allowed or allowed and not matches(ip, allowed)
            or ip.is_unspecified or ip.is_multicast):
        raise PermissionError("This IP address is not allowed to publish mobile streams.")
    return str(ip)


def client_address(settings, peer, headers, public_url=None):
    """Discard spoofable left-hand hops; never accept headers from untrusted peers."""
    ip = address(peer)
    trusted = networks(settings["trusted_proxies"])
    if (public_url and urlsplit(public_url).scheme == "https" and urlsplit(public_url).hostname not in {"localhost", "127.0.0.1", "::1"}
            and not matches(ip, trusted)):
        raise PermissionError("Configure the HTTPS proxy as trusted before enabling mobile publishing through it.")
    forwarded = headers.get_all("X-Forwarded-For", [])
    if headers.get_all("Forwarded") or len(forwarded) > 1:
        raise PermissionError("Use one X-Forwarded-For header from the configured trusted proxy.")
    if not matches(ip, trusted):
        if forwarded:
            raise PermissionError("Forwarded client addresses require a configured trusted proxy.")
        return check_address(settings, str(ip))
    if not forwarded or len(forwarded[0]) > 1024:
        raise PermissionError("The trusted proxy must supply the mobile client's real IP address.")
    hops = [part.strip() for part in forwarded[0].split(",")]
    if not 1 <= len(hops) <= 16:
        raise PermissionError("Invalid forwarded client address chain.")
    for hop in reversed(hops):
        if not matches(ip, trusted):
            break
        ip = address(hop)
    return check_address(settings, str(ip))
