from __future__ import annotations

import json
import os
import ssl
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .config import APP_DIR


IDENTITY_PATH = APP_DIR / "identity.json"
AUTH_CONFIG_PATH = APP_DIR / "auth.json"
GITHUB_API_VERSION = "2022-11-28"
GITHUB_USER_URL = "https://api.github.com/user"
GITHUB_PUBLIC_USER_URL = "https://api.github.com/users/{username}"
GITHUB_DEVICE_CODE_URL = "https://github.com/login/device/code"
GITHUB_ACCESS_TOKEN_URL = "https://github.com/login/oauth/access_token"


@dataclass(frozen=True)
class DeviceCode:
    device_code: str
    user_code: str
    verification_uri: str
    expires_in: int
    interval: int


class IdentityError(RuntimeError):
    pass


def current_identity(path: Path = IDENTITY_PATH) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    if not isinstance(data, dict) or data.get("provider") != "github":
        return None
    return data


def save_identity(identity: dict[str, Any], path: Path = IDENTITY_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(identity, indent=2), encoding="utf-8")
    path.chmod(0o600)


def clear_identity(path: Path = IDENTITY_PATH) -> bool:
    if not path.exists():
        return False
    path.unlink()
    return True


def auth_config(path: Path = AUTH_CONFIG_PATH) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def save_github_client_id(client_id: str, path: Path = AUTH_CONFIG_PATH) -> None:
    client_id = client_id.strip()
    if not client_id:
        raise IdentityError("GitHub client id is empty.")
    data = auth_config(path)
    github = data.get("github") if isinstance(data.get("github"), dict) else {}
    github["client_id"] = client_id
    data["github"] = github
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    path.chmod(0o600)


def saved_github_client_id(path: Path = AUTH_CONFIG_PATH) -> str:
    data = auth_config(path)
    github = data.get("github") if isinstance(data.get("github"), dict) else {}
    return str(github.get("client_id") or "").strip()


def login_with_token(token: str, path: Path = IDENTITY_PATH) -> dict[str, Any]:
    if not token.strip():
        raise IdentityError("GitHub token is empty.")
    user = github_authenticated_user(token)
    identity = _identity_from_github_user(user, verified=True, method="token")
    save_identity(identity, path)
    return identity


def login_with_username(username: str, path: Path = IDENTITY_PATH, *, verify_public: bool = True) -> dict[str, Any]:
    username = username.strip().lstrip("@")
    if not username:
        raise IdentityError("GitHub username is empty.")
    user: dict[str, Any] = {"login": username, "html_url": f"https://github.com/{username}"}
    if verify_public:
        try:
            user = github_public_user(username)
        except IdentityError:
            pass
    identity = _identity_from_github_user(user, verified=False, method="username")
    save_identity(identity, path)
    return identity


def request_device_code(client_id: str, scope: str = "read:user") -> DeviceCode:
    payload = _post_form(
        GITHUB_DEVICE_CODE_URL,
        {"client_id": client_id, "scope": scope},
        headers={"Accept": "application/json"},
    )
    try:
        return DeviceCode(
            device_code=str(payload["device_code"]),
            user_code=str(payload["user_code"]),
            verification_uri=str(payload["verification_uri"]),
            expires_in=int(payload.get("expires_in") or 900),
            interval=int(payload.get("interval") or 5),
        )
    except KeyError as exc:
        raise IdentityError("GitHub did not return a device code.") from exc


def poll_device_token(client_id: str, code: DeviceCode) -> str:
    deadline = time.time() + code.expires_in
    interval = max(code.interval, 1)
    while time.time() < deadline:
        time.sleep(interval)
        payload = _post_form(
            GITHUB_ACCESS_TOKEN_URL,
            {
                "client_id": client_id,
                "device_code": code.device_code,
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            },
            headers={"Accept": "application/json"},
        )
        if payload.get("access_token"):
            return str(payload["access_token"])
        error = payload.get("error")
        if error == "authorization_pending":
            continue
        if error == "slow_down":
            interval += 5
            continue
        if error in {"expired_token", "access_denied"}:
            raise IdentityError(f"GitHub device login failed: {error}.")
        if error:
            description = payload.get("error_description") or error
            raise IdentityError(f"GitHub device login failed: {description}")
    raise IdentityError("GitHub device code expired before authorization completed.")


def login_with_device(
    client_id: str, path: Path = IDENTITY_PATH, announce: Callable[[DeviceCode], None] | None = None
) -> tuple[DeviceCode, dict[str, Any]]:
    code = request_device_code(client_id)
    if announce:
        announce(code)
    token = poll_device_token(client_id, code)
    user = github_authenticated_user(token)
    identity = _identity_from_github_user(user, verified=True, method="device")
    save_identity(identity, path)
    return code, identity


def github_authenticated_user(token: str) -> dict[str, Any]:
    return _get_json(
        GITHUB_USER_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": GITHUB_API_VERSION,
        },
    )


def github_public_user(username: str) -> dict[str, Any]:
    return _get_json(
        GITHUB_PUBLIC_USER_URL.format(username=urllib.parse.quote(username)),
        headers={
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": GITHUB_API_VERSION,
        },
    )


def default_github_token() -> str:
    return os.getenv("TOKENOPS_GITHUB_TOKEN") or os.getenv("GITHUB_TOKEN") or ""


def default_github_client_id() -> str:
    return (
        os.getenv("TOKENOPS_GITHUB_CLIENT_ID", "")
        or os.getenv("GITHUB_CLIENT_ID", "")
        or os.getenv("GITHUB_OAUTH_CLIENT_ID", "")
        or saved_github_client_id()
    )


def _identity_from_github_user(user: dict[str, Any], *, verified: bool, method: str) -> dict[str, Any]:
    username = str(user.get("login") or "").strip()
    if not username:
        raise IdentityError("GitHub response did not include a login.")
    return {
        "provider": "github",
        "username": username,
        "account_id": user.get("id"),
        "name": user.get("name") or "",
        "avatar_url": user.get("avatar_url") or "",
        "html_url": user.get("html_url") or f"https://github.com/{username}",
        "verified": bool(verified),
        "method": method,
        "logged_in_at": datetime.now(timezone.utc).isoformat(),
    }


def _get_json(url: str, *, headers: dict[str, str]) -> dict[str, Any]:
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            body = response.read()
    except urllib.error.HTTPError as exc:
        raise IdentityError(f"GitHub request failed with HTTP {exc.code}.") from exc
    except urllib.error.URLError as exc:
        if _is_certificate_error(exc):
            return _request_json_with_curl("GET", url, headers=headers)
        raise IdentityError(f"GitHub request failed: {exc.reason}") from exc
    data = json.loads(body.decode("utf-8"))
    if not isinstance(data, dict):
        raise IdentityError("GitHub returned an unexpected response.")
    return data


def _post_form(url: str, form: dict[str, str], *, headers: dict[str, str]) -> dict[str, Any]:
    body = urllib.parse.urlencode(form).encode("utf-8")
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        raise IdentityError(f"GitHub request failed with HTTP {exc.code}.") from exc
    except urllib.error.URLError as exc:
        if _is_certificate_error(exc):
            return _request_json_with_curl("POST", url, headers=headers, data=body)
        raise IdentityError(f"GitHub request failed: {exc.reason}") from exc
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise IdentityError("GitHub returned an unexpected response.")
    return data


def _is_certificate_error(exc: urllib.error.URLError) -> bool:
    reason = getattr(exc, "reason", None)
    return isinstance(reason, ssl.SSLCertVerificationError) or "CERTIFICATE_VERIFY_FAILED" in str(reason)


def _request_json_with_curl(
    method: str, url: str, *, headers: dict[str, str], data: bytes | None = None
) -> dict[str, Any]:
    command = ["curl", "-fsSL", "--max-time", "20", "-X", method]
    for key, value in headers.items():
        command.extend(["-H", f"{key}: {value}"])
    if data is not None:
        command.extend(["--data", data.decode("utf-8")])
    command.append(url)
    try:
        result = subprocess.run(command, check=True, capture_output=True, text=True)
    except FileNotFoundError as exc:
        raise IdentityError("Python SSL verification failed, and curl is not available as a fallback.") from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "").strip()
        raise IdentityError(f"GitHub request failed through curl: {detail or exc.returncode}") from exc
    parsed = json.loads(result.stdout)
    if not isinstance(parsed, dict):
        raise IdentityError("GitHub returned an unexpected response.")
    return parsed
