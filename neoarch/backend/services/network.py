"""Network settings service backing Settings ▸ Proxy & Network.

Makes these controls real:
  - proxy_type/host/port  → applied to every in-app HTTP request AND exported
                            as http_proxy/https_proxy env vars so child
                            processes (pacman wrappers, npm, curl) inherit it
  - verify_ssl            → TLS certificate verification for in-app requests
  - request_timeout       → default timeout for in-app HTTP requests

Call `apply_network_env()` at startup and whenever any of these settings
change; use `urlopen()`/`default_timeout()` from this module instead of
urllib directly inside the backend.
"""

import os
import socket
import ssl
import time
import urllib.request
import threading

__all__ = ["urlopen", "default_timeout", "build_opener", "apply_network_env",
           "proxy_enabled"]

_lock = threading.Lock()
_opener = None

_PROXY_CHECK_TTL = 60.0
_PROXY_CHECK_TIMEOUT = 1.5
_proxy_health = {"url": None, "ok": True, "checked": 0.0}


def _proxy_reachable(purl: str) -> bool:
    """Cheap TCP health-check of a proxy, cached for a short TTL."""
    now = time.monotonic()
    if purl == _proxy_health["url"] and now - _proxy_health["checked"] < _PROXY_CHECK_TTL:
        return _proxy_health["ok"]
    ok = False
    try:
        from urllib.parse import urlsplit
        u = urlsplit(purl)
        default_port = 443 if u.scheme == "https" else (1080 if u.scheme == "socks5" else 80)
        with socket.create_connection((u.hostname, u.port or default_port),
                                      timeout=_PROXY_CHECK_TIMEOUT):
            ok = True
    except OSError:
        ok = False
    _proxy_health.update(url=purl, ok=ok, checked=now)
    return ok


def proxy_reachable() -> bool:
    """True when a proxy is configured and its endpoint answers a TCP connect.

    Connectivity checks that probe raw public IPs (1.1.1.1, 8.8.8.8, ...)
    give false negatives on proxy-only networks: HTTP works through the
    proxy, but direct egress is filtered. Exposing this helper lets those
    checks test the actual egress path instead.
    """
    purl = proxy_url()
    return bool(purl and _proxy_reachable(purl))


def default_timeout() -> int:
    """Configured request timeout in seconds (fallback 30)."""
    try:
        from neoarch.backend.services.settings import DEFAULT_SETTINGS
        return int(DEFAULT_SETTINGS.get('request_timeout', 30))
    except Exception:
        return 30


def _read_network_settings() -> dict:
    """Read proxy/SSL settings straight from the settings file.

    Read on each rebuild — cheap, and keeps the service decoupled from the
    GUI process state.
    """
    from neoarch.backend.services.settings import load_settings
    s = load_settings()
    return {
        "type": str(s.get('proxy_type', 'none') or 'none'),
        "host": str(s.get('proxy_host', '') or ''),
        "port": int(s.get('proxy_port', 8080) or 8080),
        "verify_ssl": bool(s.get('verify_ssl', True)),
        "timeout": int(s.get('request_timeout', 30) or 30),
    }


def proxy_url(cfg=None):
    cfg = cfg or _read_network_settings()
    ptype = cfg["type"]
    if ptype == "none" or not cfg["host"]:
        return None
    # Honour the selected proxy scheme. The old code always emitted http://,
    # so an "HTTPS" proxy was silently contacted in clear text.
    scheme = ptype if ptype in ("http", "https", "socks5") else "http"
    netloc = f"{cfg['host']}:{cfg['port']}"
    return f"{scheme}://{netloc}"


def build_opener(cfg=None) -> urllib.request.OpenerDirector:
    """Opener honouring proxy + SSL settings.

    If a proxy is configured but unreachable, falls back to a direct opener
    instead of letting every in-app request (and the signal probe, which uses
    the process-wide opener) fail.
    """
    cfg = cfg or _read_network_settings()
    handlers: list[urllib.request.BaseHandler] = []
    purl = proxy_url(cfg)
    if purl and _proxy_reachable(purl):
        if cfg["type"] == "socks5":
            # urllib has no SOCKS handler. Do not downgrade the user's
            # SOCKS5 proxy to a plaintext HTTP proxy; child processes still
            # receive socks5:// via apply_network_env().
            try:
                from neoarch.backend.services.logging_service import log_message
                log_message(
                    "SOCKS5 is not supported by in-app urllib requests; "
                    "using a direct connection for those requests.",
                    "WARNING",
                )
            except Exception:
                pass
            handlers.append(urllib.request.ProxyHandler({}))
        else:
            handlers.append(urllib.request.ProxyHandler({
                "http": purl,
                "https": purl,
            }))
    else:
        if purl:
            try:
                from neoarch.backend.services.logging_service import log_message
                log_message(
                    f"Proxy {purl} is unreachable; falling back to a direct connection.",
                    "WARNING",
                )
            except Exception:
                pass
        handlers.append(urllib.request.ProxyHandler({}))  # direct, ignore env
    if not cfg["verify_ssl"]:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        handlers.append(urllib.request.HTTPSHandler(context=ctx))
    return urllib.request.build_opener(*handlers)


def apply_network_env(env: dict | None = None) -> dict:
    """Sync proxy config into an environment dict (os.environ by default).

    Child processes launched after this call inherit the proxy.
    """
    target = os.environ if env is None else env
    cfg = _read_network_settings()
    purl = proxy_url(cfg)
    for key in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
        target.pop(key, None)
    target.pop("no_proxy", None)
    if purl and _proxy_reachable(purl):
        target["http_proxy"] = purl
        target["https_proxy"] = purl
    return target


def refresh():
    """Rebuild the shared opener; call after network settings change."""
    global _opener
    with _lock:
        _opener = build_opener()
        urllib.request.install_opener(_opener)
    apply_network_env()


def urlopen(req, timeout=None):
    """urllib.request.urlopen with configured opener and timeout.

    Only http/https URLs are allowed; file:// or custom schemes are
    rejected to avoid SSRF/file-read surprises.
    """
    from urllib.parse import urlparse
    target = req if isinstance(req, str) else (req.full_url if req else "")
    scheme = urlparse(target).scheme
    if scheme not in ("http", "https"):
        raise ValueError(f"disallowed URL scheme: {scheme!r}")
    with _lock:
        opener = _opener
    if opener is None:
        refresh()
        with _lock:
            opener = _opener
    return opener.open(req, timeout=timeout if timeout is not None else default_timeout())


def proxy_enabled() -> bool:
    return bool(proxy_url())
