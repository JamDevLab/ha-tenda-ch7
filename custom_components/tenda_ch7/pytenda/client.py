"""Minimal client for the Tenda CH7 JSON-RPC interface at /RPC2.

The camera speaks a Dahua-like JSON-RPC over HTTPS with an outdated TLS stack,
so the SSL context below deliberately relaxes several checks (see
docs/firmware-findings.md, "Live checks").
"""

from __future__ import annotations

import base64
import http.cookiejar
import json
import ssl
import urllib.request

# Methods that only read state. Everything else is refused unless the caller
# explicitly passes allow_write=True, to protect the running setup.
READ_ONLY_PREFIXES = (
    "global.login",
    "global.logout",
    "global.keepAlive",
    "global.get",
    "configManager.getConfig",
    "configManager.getDefault",
    "configManager.get",
    "magicBox.get",
    "ptz.get",
    "ptz.isMoving",
    "alarm.get",
    "eventManager.getEventTypes",
    "eventManager.getEventIndexes",
    "netApp.get",
    "userManager.getActiveUserInfoAll",
)


class WriteBlockedError(RuntimeError):
    """Raised when a non-read-only method is called without allow_write."""


class RpcError(RuntimeError):
    """Raised when the camera answers with result != true."""


def is_read_only(method: str) -> bool:
    return method.startswith(READ_ONLY_PREFIXES)


def legacy_tls_context() -> ssl.SSLContext:
    """TLS settings the camera firmware V21.5.2.12 needs.

    - TLS 1.3 ClientHello is rejected with decode_error -> cap at TLS 1.2
    - no RFC 5746 secure renegotiation -> allow legacy server connect
    - RSA-1024 self-signed certificate -> lower security level, no verification
    """
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    ctx.maximum_version = ssl.TLSVersion.TLSv1_2
    ctx.options |= ssl.OP_LEGACY_SERVER_CONNECT
    ctx.set_ciphers("DEFAULT@SECLEVEL=0")
    return ctx


def build_request(method: str, params: dict | None = None, name: str | None = None,
                  req_id: int | None = None) -> dict:
    """Build an RPC2 request body the same way the web UI does."""
    body: dict = {"method": method, "params": dict(params or {})}
    if name is not None:
        body["params"]["name"] = name
    if req_id is not None:
        body["id"] = req_id
    return body


def encode_password(password: str) -> str:
    return base64.b64encode(password.encode("utf-8")).decode("ascii")


class TendaClient:
    def __init__(self, host: str, timeout: float = 8.0):
        self.base = f"https://{host}"
        self.timeout = timeout
        self.cookies = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=legacy_tls_context()),
            urllib.request.HTTPCookieProcessor(self.cookies),
        )
        self._id = 0
        self.last_headers: dict = {}

    def call(self, method: str, params: dict | None = None, name: str | None = None,
             allow_write: bool = False) -> dict:
        if not allow_write and not is_read_only(method):
            raise WriteBlockedError(f"{method} is not read-only; pass allow_write=True")
        self._id += 1
        body = json.dumps(build_request(method, params, name, self._id)).encode()
        req = urllib.request.Request(
            self.base + "/RPC2", data=body,
            headers={"Content-Type": "application/json"}, method="POST")
        with self.opener.open(req, timeout=self.timeout) as resp:
            self.last_headers = dict(resp.headers)
            return json.loads(resp.read().decode("utf-8", "replace"))

    def login(self, username: str, password: str) -> dict:
        answer = self.call("global.login",
                           {"username": username, "password": encode_password(password)})
        if answer.get("result") is not True:
            raise AuthError(f"login failed: {answer.get('error')}")
        return answer

    def get_config(self, name: str) -> dict:
        return self.call("configManager.getConfig", name=name)


class AuthError(RpcError):
    """Wrong credentials. Never retried automatically (account lockout risk)."""


def is_session_error(answer: dict) -> bool:
    """True if the camera rejected the call because the session is gone."""
    err = answer.get("error") or {}
    # Observed: {"error": {"code": 401, "message": "unauthorized"}}. Whether an
    # expired session uses the same code is not verified yet.
    return isinstance(err, dict) and err.get("code") == 401


class Session:
    """Keeps one logged-in session per camera and re-logs in carefully.

    - At most one login attempt per `min_login_interval` seconds.
    - An AuthError disables further logins until `reset_auth()` is called.
    Not thread-safe; callers serialize access (HA runs it in one executor job
    at a time per camera, the bridge uses one thread per camera).
    """

    def __init__(self, host: str, username: str, password: str,
                 min_login_interval: float = 60.0, timeout: float = 8.0,
                 client_factory=TendaClient, clock=None):
        import time
        self.host, self.username, self.password = host, username, password
        self.min_login_interval = min_login_interval
        self._clock = clock or time.monotonic
        self._client_factory = client_factory
        self._timeout = timeout
        self.client = None
        self._last_login = None
        self.auth_failed = False

    def reset_auth(self, password: str | None = None) -> None:
        if password is not None:
            self.password = password
        self.auth_failed = False
        self._last_login = None

    def _login(self) -> None:
        if self.auth_failed:
            raise AuthError("previous login failed; fix credentials first")
        now = self._clock()
        if self._last_login is not None and now - self._last_login < self.min_login_interval:
            raise RpcError("login throttled")
        self._last_login = now
        client = self._client_factory(self.host, timeout=self._timeout)
        try:
            client.login(self.username, self.password)
        except AuthError:
            self.auth_failed = True
            raise
        self.client = client

    def call(self, method: str, params: dict | None = None, name: str | None = None,
             allow_write: bool = False) -> dict:
        if self.client is None:
            self._login()
        answer = self.client.call(method, params, name, allow_write)
        if is_session_error(answer):
            self.client = None
            self._login()
            answer = self.client.call(method, params, name, allow_write)
        return answer

    def get_table(self, name: str):
        """Return a config's table, or raise RpcError.

        Most configs answer with ``params = {"table": {...}}``. Per-channel
        configs (VideoColor, VideoWidget, VideoInOptions) answer with ``params``
        being the list itself; return that list as-is.
        """
        answer = self.call("configManager.getConfig", name=name)
        if answer.get("result") is not True:
            raise RpcError(f"getConfig {name} failed: {answer.get('error') or answer.get('params')}")
        params = answer.get("params")
        if isinstance(params, dict):
            return params.get("table")
        return params

    def set_table(self, name: str, table) -> None:
        """Write a complete config table, exactly like the web UI does."""
        answer = self.call("configManager.setConfig", {"table": table}, name=name,
                           allow_write=True)
        if answer.get("result") is not True:
            raise RpcError(f"setConfig {name} failed: {answer.get('error') or answer.get('params')}")

    def keep_alive(self) -> None:
        if self.client is not None:
            self.call("global.keepAlive")

    def logout(self) -> None:
        if self.client is not None:
            try:
                self.client.call("global.logout")
            except Exception:  # noqa: BLE001 - best effort on shutdown
                pass
            self.client = None
