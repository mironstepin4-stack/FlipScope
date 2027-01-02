from __future__ import annotations

import base64
import gzip
import hashlib
import hmac
import json
import mimetypes
import os
import pickle
import re
import secrets
import shutil
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from phone_hunter.models import Listing
from phone_hunter.normalize import extract_flags, parse_phone
from phone_hunter.scoring import Deal, Settings, analyze_listings, trim_price_outliers

ROOT = Path(__file__).resolve().parent
WEB_ROOT = ROOT / "web"
SOURCE_DATA_DIR = ROOT / "data"
# На хостинге с постоянным диском можно задать FLIPSCOPE_DATA_DIR=/var/data:
# аккаунты, коды, usage и настройки будут жить на диске и переживут перезапуск.
DATA_DIR = Path(os.environ.get("FLIPSCOPE_DATA_DIR", str(SOURCE_DATA_DIR))).expanduser().resolve()
if DATA_DIR != SOURCE_DATA_DIR.resolve():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    for _seed_name in (
        "sample_listings.json",
        "avito_live.json",
        "alerts.json",
        "alert_state.json",
        "telegram_digest_state.json",
        "queries.txt",
        "settings.json",
        "deals_cache.pkl",
        "catalog_cache.json",
    ):
        _seed_src = SOURCE_DATA_DIR / _seed_name
        _seed_dst = DATA_DIR / _seed_name
        if _seed_src.is_file() and not _seed_dst.exists():
            try:
                shutil.copy2(_seed_src, _seed_dst)
            except OSError:
                pass
SAMPLE_FILE = DATA_DIR / "sample_listings.json"
USAGE_FILE = DATA_DIR / "usage.json"
LIVE_FILE = DATA_DIR / "avito_live.json"
ALERTS_FILE = DATA_DIR / "alerts.json"
ALERT_STATE_FILE = DATA_DIR / "alert_state.json"
CODES_FILE = DATA_DIR / "activation_codes.json"
SETTINGS_FILE = DATA_DIR / "settings.json"
ACCOUNTS_FILE = DATA_DIR / "accounts.json"
DEALS_CACHE_FILE = DATA_DIR / "deals_cache.pkl"
CATALOG_CACHE_FILE = DATA_DIR / "catalog_cache.json"
# Версия формата/логики кэшей: поднимать при изменении скоринга или чистки цен,
# чтобы старые кэши с тем же SHA базы не использовались.
CACHE_VERSION = 2
# Минимум чистых объявлений, чтобы показывать медианную цену модели в каталоге.
LOW_CONFIDENCE_COUNT = 3
JOURNAL_FILE = DATA_DIR / "journal.json"
WATCH_FILE = DATA_DIR / "watchlist.json"
TG_LINKS_FILE = DATA_DIR / "telegram_links.json"
SNAPSHOT_STATUS_FILE = DATA_DIR / "snapshot_status.json"
LIVE_SUMMARY_FILE = DATA_DIR / "live_summary.json"
TG_DIGEST_STATE_FILE = DATA_DIR / "telegram_digest_state.json"


def _load_dotenv(path: Path) -> None:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv(ROOT / ".env")

HOST = os.environ.get("FLIPSCOPE_HOST", "127.0.0.1").strip() or "127.0.0.1"
PORT = int(os.environ.get("FLIPSCOPE_PORT") or os.environ.get("PORT") or "8765")
MAX_BODY = 2_000_000
SNAPSHOT_MAX_BODY = 90_000_000
FREE_LIMIT = max(1, int(os.environ.get("FLIPSCOPE_FREE_LIMIT", "5")))
PROMO_CODE = os.environ.get("FLIPSCOPE_PROMO_CODE", "DEMO").strip().upper()
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "").strip()
if not ADMIN_PASSWORD:
    # Некоторые хостинги (например, Amvera) запрещают «!» и кавычки в переменных.
    # Тогда пароль можно передать в base64 через ADMIN_PASSWORD_B64.
    _admin_b64 = os.environ.get("ADMIN_PASSWORD_B64", "").strip()
    if _admin_b64:
        try:
            ADMIN_PASSWORD = base64.b64decode(_admin_b64).decode("utf-8").strip()
        except Exception:
            ADMIN_PASSWORD = ""
_public_base = ""
# Адрес платформы (Render/Railway/Fly) важнее локального PUBLIC_BASE_URL из .env.
if os.environ.get("RENDER_EXTERNAL_URL"):
    _public_base = os.environ["RENDER_EXTERNAL_URL"].strip().rstrip("/")
elif os.environ.get("RAILWAY_PUBLIC_DOMAIN"):
    _public_base = "https://" + os.environ["RAILWAY_PUBLIC_DOMAIN"].strip().strip("/")
elif os.environ.get("FLY_APP_NAME"):
    _public_base = f"https://{os.environ['FLY_APP_NAME'].strip()}.fly.dev"
if not _public_base:
    _public_base = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
PUBLIC_BASE_URL = _public_base or f"http://127.0.0.1:{PORT}"
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
TELEGRAM_API_BASE = os.environ.get("TELEGRAM_API_BASE", "https://api.telegram.org").rstrip("/")
ALERT_TIERS = {
    tier.strip().upper()
    for tier in os.environ.get("ALERT_TIERS", "HOT,CHECK").split(",")
    if tier.strip()
}
CSP_HEADER = (
    "default-src 'self'; "
    "img-src 'self' data: https://img.avito.st https://*.img.avito.st; "
    "style-src 'self' 'unsafe-inline'; "
    "script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval'; "
    "connect-src 'self' blob:; "
    "worker-src 'self' blob:; "
    "font-src 'self' data:; "
    "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'"
)
COOKIE_NAME = "fs_uid"
COOKIE_MAX_AGE = 60 * 60 * 24 * 365
SESSION_COOKIE = "fs_session"
SESSION_MAX_AGE = 60 * 60 * 24 * 365
MAX_DEVICES = max(1, min(10, int(os.environ.get("FLIPSCOPE_MAX_DEVICES", "5"))))

mimetypes.add_type("application/wasm", ".wasm")
mimetypes.add_type("model/gltf-binary", ".glb")


class UsageStore:
    """Простой счётчик поисков по анонимному cookie. Не заменяет настоящую авторизацию."""

    def __init__(self, path: Path, free_limit: int) -> None:
        self.path = path
        self.free_limit = free_limit
        self._lock = threading.Lock()
        self._data: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self._data = raw
        except (OSError, json.JSONDecodeError):
            self._data = {}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def _entry(self, client_id: str) -> dict:
        entry = self._data.setdefault(client_id, {"used": 0, "subscribed": False})
        entry.setdefault("used", 0)
        entry.setdefault("subscribed", False)
        return entry

    def _snapshot(self, entry: dict) -> dict:
        used = int(entry.get("used", 0))
        until_raw = entry.get("subscribed_until")
        until_dt = None
        if until_raw:
            try:
                until_dt = datetime.fromisoformat(str(until_raw))
                if until_dt.tzinfo is None:
                    until_dt = until_dt.replace(tzinfo=timezone.utc)
            except ValueError:
                until_dt = None
        subscribed = bool(entry.get("subscribed"))
        if subscribed and until_dt is not None and until_dt <= datetime.now(timezone.utc):
            subscribed = False
        revoked = bool(entry.get("revoked")) and not subscribed
        remaining = 0 if (subscribed or revoked) else max(0, self.free_limit - used)
        return {
            "used": used,
            "limit": self.free_limit,
            "remaining": remaining,
            "subscribed": subscribed,
            "subscribed_until": until_dt.isoformat(timespec="seconds") if subscribed and until_dt else None,
            "plan": entry.get("plan") if subscribed else None,
            "revoked": revoked,
            "revoked_at": entry.get("revoked_at") if revoked else None,
            "revoked_reason": str(entry.get("revoked_reason") or "") if revoked else "",
        }

    def snapshot(self, client_id: str) -> dict:
        with self._lock:
            return self._snapshot(self._entry(client_id))

    def record_search(self, client_id: str) -> tuple[bool, dict]:
        with self._lock:
            entry = self._entry(client_id)
            snap = self._snapshot(entry)
            if snap["subscribed"]:
                return True, snap
            if entry["used"] >= self.free_limit:
                return False, snap
            entry["used"] = int(entry["used"]) + 1
            entry["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            self._save()
            return True, self._snapshot(entry)

    def activate_promo(self, client_id: str, code: str) -> bool:
        if not code or code.strip().upper() != PROMO_CODE:
            return False
        with self._lock:
            entry = self._entry(client_id)
            entry["subscribed"] = True
            entry["subscribed_until"] = None
            entry["plan"] = "DEMO"
            entry["revoked"] = False
            entry["revoked_at"] = None
            entry["revoked_reason"] = ""
            entry["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            self._save()
            return True

    def activate_days(self, client_id: str, days: int, plan: str = "") -> dict:
        """Выдаёт/продлевает подписку на days дней. Если подписка активна — продлевает от даты окончания."""
        with self._lock:
            entry = self._entry(client_id)
            now = datetime.now(timezone.utc)
            base = now
            if entry.get("subscribed") and entry.get("subscribed_until"):
                try:
                    current = datetime.fromisoformat(str(entry["subscribed_until"]))
                    if current.tzinfo is None:
                        current = current.replace(tzinfo=timezone.utc)
                    if current > now:
                        base = current
                except ValueError:
                    pass
            new_until = base + timedelta(days=max(1, int(days)))
            entry["subscribed"] = True
            entry["subscribed_until"] = new_until.isoformat(timespec="seconds")
            entry["plan"] = plan or f"{days} дней"
            entry["revoked"] = False
            entry["revoked_at"] = None
            entry["revoked_reason"] = ""
            entry["updated_at"] = now.isoformat(timespec="seconds")
            entry["subscribed_at"] = now.isoformat(timespec="seconds")
            self._save()
            return self._snapshot(entry)

    def revoke(self, client_id: str, reason: str = "", mark_revoked: bool = True) -> None:
        """Останавливает гостевую подписку.
        mark_revoked=True — владелец отозвал доступ: клиент увидит «Подписка отозвана» и причину.
        mark_revoked=False — технический перенос подписки в аккаунт, без статуса отзыва.
        """
        with self._lock:
            entry = self._entry(client_id)
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            entry["subscribed"] = False
            entry["subscribed_until"] = None
            entry["plan"] = None
            entry["revoked"] = bool(mark_revoked)
            entry["revoked_at"] = now if mark_revoked else None
            entry["revoked_reason"] = str(reason or "").strip()[:200] if mark_revoked else ""
            entry["used"] = max(int(entry.get("used", 0)), self.free_limit)
            entry["updated_at"] = now
            self._save()

    def stats(self) -> dict:
        with self._lock:
            active = 0
            total = 0
            now = datetime.now(timezone.utc)
            for entry in self._data.values():
                if not isinstance(entry, dict):
                    continue
                total += 1
                if not entry.get("subscribed"):
                    continue
                until_raw = entry.get("subscribed_until")
                if not until_raw:
                    active += 1
                    continue
                try:
                    until = datetime.fromisoformat(str(until_raw))
                    if until.tzinfo is None:
                        until = until.replace(tzinfo=timezone.utc)
                    if until > now:
                        active += 1
                except ValueError:
                    active += 1
            return {"active_subscriptions": active, "total_clients": total}


LOGIN_RE = re.compile(r"^[a-zA-Z0-9_.@-]{3,32}$")
PBKDF2_ROUNDS = 150_000


def _validate_credentials(login: object, password: object) -> tuple[str, str, str | None]:
    login_clean = str(login or "").strip()
    password_text = str(password or "")
    if not LOGIN_RE.match(login_clean):
        return "", "", "Логин: 3–32 символа, латиница, цифры и _ . @ -"
    if len(password_text) < 6 or len(password_text) > 72:
        return "", "", "Пароль должен быть от 6 до 72 символов"
    return login_clean, password_text, None


class AccountsStore:
    """Аккаунты подписчиков: логин + пароль (PBKDF2), сессии устройств и срок подписки."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._accounts: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and isinstance(raw.get("accounts"), dict):
                self._accounts = raw["accounts"]
        except (OSError, json.JSONDecodeError):
            self._accounts = {}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"accounts": self._accounts}, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.path)

    @staticmethod
    def _hash_password(password: str, salt_hex: str) -> str:
        return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), PBKDF2_ROUNDS).hex()

    @staticmethod
    def _hash_token(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def _find_by_login(self, login_lower: str) -> dict | None:
        for account in self._accounts.values():
            if isinstance(account, dict) and account.get("login_lower") == login_lower:
                return account
        return None

    def has_login(self, login: str) -> bool:
        login_lower = str(login or "").strip().lower()
        with self._lock:
            return self._find_by_login(login_lower) is not None

    def authenticate(self, login: str, password: str) -> str | None:
        login_lower = str(login or "").strip().lower()
        with self._lock:
            account = self._find_by_login(login_lower)
            if not account:
                return None
            salt = str(account.get("pass_salt") or "")
            expected = str(account.get("pass_hash") or "")
            try:
                actual = self._hash_password(str(password or ""), salt)
            except ValueError:
                return None
            if not hmac.compare_digest(actual, expected):
                return None
            account["last_login_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            self._save()
            return str(account.get("id"))

    def ensure_account(self, login: str, password: str) -> tuple[str | None, str | None]:
        """Возвращает существующий аккаунт (если пароль верный) или создаёт новый."""
        login_clean = str(login or "").strip()
        login_lower = login_clean.lower()
        with self._lock:
            account = self._find_by_login(login_lower)
            if account:
                salt = str(account.get("pass_salt") or "")
                expected = str(account.get("pass_hash") or "")
                try:
                    actual = self._hash_password(str(password or ""), salt)
                except ValueError:
                    actual = ""
                if not hmac.compare_digest(actual, expected):
                    return None, "Логин уже занят. Если это твой аккаунт — введи верный пароль, чтобы продлить подписку."
                account["last_login_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                self._save()
                return str(account.get("id")), None
            salt = secrets.token_hex(16)
            account_id = secrets.token_hex(8)
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            self._accounts[account_id] = {
                "id": account_id,
                "login": login_clean,
                "login_lower": login_lower,
                "pass_salt": salt,
                "pass_hash": self._hash_password(password, salt),
                "created_at": now,
                "last_login_at": now,
                "subscribed": False,
                "subscribed_until": None,
                "plan": "",
                "devices": {},
            }
            self._save()
            return account_id, None

    def grant(self, account_id: str, days: int = 0, plan: str = "", use_until: str | None = None) -> bool:
        with self._lock:
            account = self._accounts.get(account_id)
            if not isinstance(account, dict):
                return False
            now = datetime.now(timezone.utc)
            current = _parse_iso(account.get("subscribed_until"))
            if use_until:
                migrated = _parse_iso(use_until)
                new_until = migrated if migrated and migrated > now else now + timedelta(days=1)
                if current and current > new_until:
                    new_until = current
            else:
                base = current if (account.get("subscribed") and current and current > now) else now
                new_until = base + timedelta(days=max(1, int(days)))
            account["subscribed"] = True
            account["subscribed_until"] = new_until.isoformat(timespec="seconds")
            account["plan"] = plan or f"{max(1, int(days))} дней"
            account["revoked"] = False
            account["revoked_at"] = None
            account["revoked_reason"] = ""
            account["updated_at"] = now.isoformat(timespec="seconds")
            if not use_until:
                account["subscribed_at"] = now.isoformat(timespec="seconds")
            self._save()
            return True

    def revoke(self, account_id: str, reason: str = "") -> None:
        """Отзывает подписку аккаунта. Сессии сохраняются, чтобы клиент увидел статус «Подписка отозвана» и причину."""
        with self._lock:
            account = self._accounts.get(account_id)
            if not isinstance(account, dict):
                return
            now = datetime.now(timezone.utc)
            account["subscribed"] = False
            account["subscribed_until"] = None
            account["plan"] = ""
            account["revoked"] = True
            account["revoked_at"] = now.isoformat(timespec="seconds")
            account["revoked_reason"] = str(reason or "").strip()[:200]
            account["updated_at"] = now.isoformat(timespec="seconds")
            self._save()

    def add_device(self, account_id: str, token: str, user_agent: str = "") -> bool:
        """Привязывает новую сессию; лишние устройства отключаются (FLIPSCOPE_MAX_DEVICES, по умолчанию 5)."""
        if not account_id or not token:
            return False
        with self._lock:
            account = self._accounts.get(account_id)
            if not isinstance(account, dict):
                return False
            devices = account.get("devices") if isinstance(account.get("devices"), dict) else {}
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            devices[self._hash_token(token)] = {
                "created_at": now,
                "created_ts": time.time(),
                "last_seen_at": now,
                "user_agent": str(user_agent or "")[:180],
            }
            if len(devices) > MAX_DEVICES:
                ordered = sorted(
                    devices.items(),
                    key=lambda item: float((item[1] or {}).get("created_ts") or 0.0),
                    reverse=True,
                )
                devices = dict(ordered[:MAX_DEVICES])
            account["devices"] = devices
            self._save()
            return True

    def resolve(self, token: str) -> str | None:
        if not token:
            return None
        token_hash = self._hash_token(token)
        with self._lock:
            for account_id, account in self._accounts.items():
                if not isinstance(account, dict):
                    continue
                devices = account.get("devices")
                if isinstance(devices, dict) and token_hash in devices:
                    devices[token_hash]["last_seen_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                    return str(account_id)
        return None

    def remove_device(self, token: str) -> None:
        if not token:
            return
        token_hash = self._hash_token(token)
        with self._lock:
            changed = False
            for account in self._accounts.values():
                if isinstance(account, dict) and isinstance(account.get("devices"), dict):
                    if token_hash in account["devices"]:
                        account["devices"].pop(token_hash, None)
                        changed = True
            if changed:
                self._save()

    def snapshot(self, account_id: str | None) -> dict | None:
        if not account_id:
            return None
        with self._lock:
            account = self._accounts.get(account_id)
            if not isinstance(account, dict):
                return None
            until = _parse_iso(account.get("subscribed_until"))
            now = datetime.now(timezone.utc)
            active = bool(account.get("subscribed")) and (until is None or until > now)
            revoked = bool(account.get("revoked")) and not active
            return {
                "id": account_id,
                "login": str(account.get("login") or ""),
                "subscribed": active,
                "subscribed_until": until.isoformat(timespec="seconds") if active and until else None,
                "plan": account.get("plan") or "" if active else "",
                "devices": len(account.get("devices") or {}) if isinstance(account.get("devices"), dict) else 0,
                "max_devices": MAX_DEVICES,
                "expired": bool(not active and not revoked and account.get("subscribed_until")),
                "revoked": revoked,
                "revoked_at": account.get("revoked_at") if revoked else None,
                "revoked_reason": str(account.get("revoked_reason") or "") if revoked else "",
            }

    def stats(self) -> dict:
        with self._lock:
            total = len(self._accounts)
            active = 0
            now = datetime.now(timezone.utc)
            for account in self._accounts.values():
                if not isinstance(account, dict) or not account.get("subscribed"):
                    continue
                until = _parse_iso(account.get("subscribed_until"))
                if until is None or until > now:
                    active += 1
            return {"accounts": total, "active_subscriptions": active}


class UserItemsStore:
    """Списки записей по аккаунтам: journal.json (сделки) и watchlist.json (наблюдения)."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._items: dict[str, list] = {}
        self._load()

    def _load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raw = {}
        if isinstance(raw, dict) and isinstance(raw.get("items"), dict):
            raw = raw["items"]
        if isinstance(raw, dict):
            self._items = {str(k): v for k, v in raw.items() if isinstance(v, list)}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"items": self._items}, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.path)

    def list(self, account_id: str) -> list[dict]:
        with self._lock:
            return [dict(item) for item in self._items.get(account_id, []) if isinstance(item, dict)]

    def replace(self, account_id: str, items: list[dict]) -> None:
        with self._lock:
            if items:
                self._items[account_id] = items
            else:
                self._items.pop(account_id, None)
            self._save()

    def upsert(self, account_id: str, item: dict, limit: int = 300) -> list[dict]:
        with self._lock:
            items = list(self._items.get(account_id, []))
            for idx, existing in enumerate(items):
                if isinstance(existing, dict) and existing.get("id") == item.get("id"):
                    items[idx] = item
                    break
            else:
                items.insert(0, item)
            items = items[:limit]
            self._items[account_id] = items
            self._save()
            return [dict(x) for x in items]

    def delete(self, account_id: str, item_id: str) -> bool:
        with self._lock:
            current = self._items.get(account_id, [])
            items = [x for x in current if isinstance(x, dict) and x.get("id") != item_id]
            if len(items) == len(current):
                return False
            if items:
                self._items[account_id] = items
            else:
                self._items.pop(account_id, None)
            self._save()
            return True

    def all(self) -> dict[str, list[dict]]:
        with self._lock:
            return {k: [dict(x) for x in v if isinstance(x, dict)] for k, v in self._items.items()}


USAGE = UsageStore(USAGE_FILE, FREE_LIMIT)
ACCOUNTS = AccountsStore(ACCOUNTS_FILE)
JOURNAL_STORE = UserItemsStore(JOURNAL_FILE)
WATCH_STORE = UserItemsStore(WATCH_FILE)
_AUTH_LOCK = threading.Lock()
_AUTH_FAILS: dict[str, list[float]] = {}
AUTH_MAX_FAILS = 10
AUTH_WINDOW_SEC = 600


def _auth_blocked(key: str) -> bool:
    now = time.time()
    with _AUTH_LOCK:
        fails = [stamp for stamp in _AUTH_FAILS.get(key, []) if now - stamp < AUTH_WINDOW_SEC]
        _AUTH_FAILS[key] = fails
        return len(fails) >= AUTH_MAX_FAILS


def _auth_fail(key: str) -> None:
    now = time.time()
    with _AUTH_LOCK:
        fails = [stamp for stamp in _AUTH_FAILS.get(key, []) if now - stamp < AUTH_WINDOW_SEC]
        fails.append(now)
        _AUTH_FAILS[key] = fails


def _auth_clear(key: str) -> None:
    with _AUTH_LOCK:
        _AUTH_FAILS.pop(key, None)


_RATE_LOCK = threading.Lock()
_RATE_HITS: dict[str, list[float]] = {}


def _rate_ok(key: str, limit: int, window: float = 60.0) -> bool:
    """Простой лимит запросов в минуту на IP (защита от перебора и парсинга)."""
    now = time.time()
    with _RATE_LOCK:
        hits = [stamp for stamp in _RATE_HITS.get(key, []) if now - stamp < window]
        if len(hits) >= limit:
            _RATE_HITS[key] = hits
            return False
        hits.append(now)
        _RATE_HITS[key] = hits
        if len(_RATE_HITS) > 4000:
            for stale in [k for k, v in _RATE_HITS.items() if not v or now - v[-1] > 600]:
                _RATE_HITS.pop(stale, None)
        return True


def _apply_account(usage: dict, account: dict | None) -> dict:
    """Добавляет к гостевому снимку данные аккаунта; активная подписка аккаунта даёт безлимит."""
    usage.setdefault("revoked", False)
    usage.setdefault("revoked_at", None)
    usage.setdefault("revoked_reason", "")
    if not account:
        usage["account"] = None
        return usage
    usage["account"] = {
        "login": account["login"],
        "devices": account["devices"],
        "max_devices": account["max_devices"],
        "expired": account["expired"],
        "revoked": account["revoked"],
        "revoked_at": account["revoked_at"],
        "revoked_reason": account["revoked_reason"],
    }
    if account["subscribed"]:
        usage["subscribed"] = True
        usage["remaining"] = 0
        usage["subscribed_until"] = account["subscribed_until"]
        usage["plan"] = account["plan"]
        usage["revoked"] = False
        usage["revoked_at"] = None
        usage["revoked_reason"] = ""
    elif account["revoked"]:
        # Владелец отозвал подписку: клиент видит статус и причину, но доступ остановлен.
        usage["subscribed"] = False
        usage["remaining"] = 0
        usage["subscribed_until"] = None
        usage["plan"] = None
        usage["revoked"] = True
        usage["revoked_at"] = account["revoked_at"]
        usage["revoked_reason"] = account["revoked_reason"]
    else:
        usage["revoked"] = False
        usage["revoked_at"] = None
        usage["revoked_reason"] = ""
    return usage
LIVE_LOCK = threading.Lock()
CODES_LOCK = threading.Lock()
ADMIN_LOCK = threading.Lock()
ADMIN_TOKENS: dict[str, float] = {}
ADMIN_TOKEN_TTL = 12 * 60 * 60
ADMIN_COOKIE = "fs_admin"
CODE_TTL_DAYS = 30
DEFAULT_SETTINGS = {
    "contact_telegram": os.environ.get("CONTACT_TELEGRAM", "").strip().lstrip("@"),
    "contact_whatsapp": os.environ.get("CONTACT_WHATSAPP", "").strip(),
    "contact_vk": os.environ.get("CONTACT_VK", "").strip(),
    "card_number": os.environ.get("CARD_NUMBER", "").strip(),
    "card_holder": os.environ.get("CARD_HOLDER", "").strip(),
    "price_30": 149,
    "price_90": 399,
    "telegram_bot_token": os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(),
    "telegram_channel": os.environ.get("TELEGRAM_CHAT_ID", "").strip(),
    # Автоподборка горячих лотов в Telegram-канал: каждый лот — отдельный пост с фото.
    "tg_digest_enabled": True,
    "tg_digest_minutes": 120,
    "tg_digest_limit": 3,
}

# Крупные города: их лоты уходят в канал раньше остальных (Москва — всегда первая).
TG_DIGEST_BIG_CITIES = {
    "москва", "санкт-петербург", "новосибирск", "екатеринбург", "казань", "нижний новгород",
    "челябинск", "самара", "омск", "ростов-на-дону", "уфа", "красноярск", "воронеж", "пермь",
    "волгоград", "краснодар", "саратов", "тюмень", "тольятти", "ижевск", "барнаул", "ульяновск",
    "иркутск", "хабаровск", "ярославль", "владивосток", "махачкала", "томск", "оренбург",
    "кемерово", "новокузнецк", "рязань", "астрахань", "пенза", "липецк", "киров", "чебоксары",
    "калининград", "тула", "курск", "сочи", "ставрополь", "тверь", "брянск", "иваново", "белгород",
    "сургут", "владимир", "нижний тагил", "архангельск", "калуга", "смоленск", "волжский", "курган",
    "орел", "череповец", "вологда", "саранск", "тамбов", "якутск", "грозный", "стерлитамак",
    "кострома", "петрозаводск", "нижневартовск", "новороссийск", "йошкар-ола", "абакан",
    "магнитогорск",
    # Ближнее Подмосковье — фактически рынок Москвы.
    "химки", "мытищи", "балашиха", "подольск", "королев", "люберцы", "красногорск", "одинцово",
}


def _as_bool(value: object, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value if value is not None else "").strip().lower()
    if text in ("1", "true", "yes", "on", "да", "вкл"):
        return True
    if text in ("0", "false", "no", "off", "нет", "выкл"):
        return False
    return default


def _normalize_query(query: str) -> list[str]:
    text = (query or "").lower().replace("ё", "е")
    replacements = {
        "айфон": "iphone",
        "эпл": "apple",
        "самсунг": "samsung",
        "галакси": "galaxy",
        "оппо": "oppo",
        "ванплас": "oneplus",
        "ван плюс": "oneplus",
        "реалми": "realme",
        "хонор": "honor",
        "пиксель": "pixel",
        "сяоми": "xiaomi",
        "редми": "redmi",
        "поко": "poco",
        "виво": "vivo",
        "гб": "gb",
        "гиг": "gb",
        "тб": "tb",
    }
    for source, target in replacements.items():
        text = text.replace(source, target)
    text = text.replace("promax", "pro max")
    if re.search(r"\bse\b", text):
        # «iPhone SE 2022» у нас называется iPhone SE 3, «SE 2020» — iPhone SE 2.
        text = re.sub(r"\b2022\b", "3", text)
        text = re.sub(r"\b2020\b", "2", text)
    return [token for token in re.split(r"[\s,;+/]+", text) if token]


_MATCH_REPLACEMENTS = (
    ("айфон", "iphone"), ("эпл", "apple"), ("самсунг", "samsung"), ("галакси", "galaxy"),
    ("оппо", "oppo"), ("ванплас", "oneplus"), ("ван плюс", "oneplus"), ("реалми", "realme"),
    ("хонор", "honor"), ("пиксель", "pixel"), ("сяоми", "xiaomi"), ("редми", "redmi"),
    ("поко", "poco"), ("виво", "vivo"), ("гб", "gb"), ("гиг", "gb"), ("тб", "tb"),
)

CITY_ALIASES = {
    "спб": "санкт-петербург", "питер": "санкт-петербург", "мск": "москва",
    "екб": "екатеринбург", "нск": "новосибирск", "нн": "нижний новгород",
    "крд": "краснодар", "ростов": "ростов-на-дону", "екат": "екатеринбург",
}

CONDITION_COEF = {
    "excellent": (1.03, "Отличное"), "good": (1.0, "Хорошее"), "average": (0.85, "Среднее"),
    "repair": (0.6, "Требует ремонта"), "parts": (0.35, "На запчасти"),
    "отличное": (1.03, "Отличное"), "хорошее": (1.0, "Хорошее"), "среднее": (0.85, "Среднее"),
    "требует ремонта": (0.6, "Требует ремонта"), "на запчасти": (0.35, "На запчасти"),
}


def _match_norm(text: object) -> str:
    value = str(text or "").lower().replace("ё", "е").replace("\u00a0", " ")
    for source, target in _MATCH_REPLACEMENTS:
        value = value.replace(source, target)
    value = re.sub(r"(\d)\s+(gb|tb)\b", r"\1\2", value)
    value = re.sub(r"\s+", " ", value)
    return value


def _match_tokens(text: object) -> list[str]:
    return [token for token in re.split(r"[\s,;+]+", _match_norm(text)) if len(token) >= 2 or token.isdigit()]


def _norm_city(value: object) -> str:
    text = str(value or "").lower().replace("ё", "е").strip()
    text = re.sub(r"^(?:г\.?\s*|город\s+)", "", text).strip()
    text = re.sub(r"\s+", " ", text)
    return CITY_ALIASES.get(text, text)


CATALOG_3D = {
    "iphone 15 pro max": "/assets/models/iphone15.glb",
    "iphone 14 pro max": "/assets/models/iphone14promax.glb",
}


_CATALOG_LOCK = threading.Lock()
_CATALOG_CACHE: dict = {"key": None, "data": None}
_CITIES_LOCK = threading.Lock()
_CITIES_BUILD_LOCK = threading.Lock()
_CITIES_CACHE: dict = {"key": None, "data": None}
_WARM_LOCK = threading.RLock()


def _cities_payload() -> dict:
    key = _live_file_key()
    if key is None:
        return {"cities": [], "total": 0}
    with _CITIES_LOCK:
        if _CITIES_CACHE["key"] == key and _CITIES_CACHE["data"]:
            return _CITIES_CACHE["data"]
    with _CITIES_BUILD_LOCK:
        with _CITIES_LOCK:
            if _CITIES_CACHE["key"] == key and _CITIES_CACHE["data"]:
                return _CITIES_CACHE["data"]
        rows = [row for row in _load_live_rows() if isinstance(row, dict)]
        cities = _exchange_cities(rows)
        total = len({str(row.get("city") or "").strip() for row in rows if str(row.get("city") or "").strip()})
        data = {"cities": cities, "total": total}
        with _CITIES_LOCK:
            _CITIES_CACHE.update({"key": key, "data": data})
        return data


def _price_stats(prices: list[float]) -> tuple[int, int, int] | None:
    """Количество, минимум и медиана по «реалистичным» ценам (отсекаем явный мусор)."""
    if not prices:
        return None
    kept = trim_price_outliers([int(round(p)) for p in prices if p and p > 0])
    if not kept:
        return None
    n = len(kept)
    median = kept[n // 2] if n % 2 else (kept[n // 2 - 1] + kept[n // 2]) / 2
    return n, round(kept[0]), round(median)


def _catalog_base() -> dict:
    """Каталог по всей живой базе с разбивкой по городам; пересобирается при изменении avito_live.json."""
    try:
        stat = LIVE_FILE.stat()
        cache_key = (stat.st_mtime_ns, stat.st_size)
    except OSError:
        cache_key = None
    with _CATALOG_LOCK:
        if cache_key is not None and _CATALOG_CACHE["key"] == cache_key and _CATALOG_CACHE["data"]:
            return _CATALOG_CACHE["data"]

    sha = _live_sha()
    if sha and CATALOG_CACHE_FILE.is_file():
        try:
            cached_doc = json.loads(CATALOG_CACHE_FILE.read_text(encoding="utf-8"))
            if (
                isinstance(cached_doc, dict)
                and cached_doc.get("live_sha") == sha
                and cached_doc.get("cache_version") == CACHE_VERSION
                and isinstance(cached_doc.get("data"), dict)
            ):
                with _CATALOG_LOCK:
                    _CATALOG_CACHE["key"] = cache_key
                    _CATALOG_CACHE["data"] = cached_doc["data"]
                return cached_doc["data"]
        except (OSError, json.JSONDecodeError):
            pass

    with _WARM_LOCK:
        # Пока ждали освобождения кэша, его мог собрать фоновый прогрев.
        if sha and CATALOG_CACHE_FILE.is_file():
            try:
                cached_doc = json.loads(CATALOG_CACHE_FILE.read_text(encoding="utf-8"))
                if (
                    isinstance(cached_doc, dict)
                    and cached_doc.get("live_sha") == sha
                    and cached_doc.get("cache_version") == CACHE_VERSION
                    and isinstance(cached_doc.get("data"), dict)
                ):
                    with _CATALOG_LOCK:
                        _CATALOG_CACHE["key"] = cache_key
                        _CATALOG_CACHE["data"] = cached_doc["data"]
                    return cached_doc["data"]
            except (OSError, json.JSONDecodeError):
                pass
        return _compute_catalog_base(sha, cache_key)


def _compute_catalog_base(sha: str, cache_key) -> dict:
    rows = _load_live_rows()
    groups: dict[str, dict] = {}
    brands: dict[str, int] = {}
    for row in rows:
        title = str(row.get("title") or "")
        description = str(row.get("description") or "")
        config = parse_phone(title, description)
        if config is None:
            continue
        # Не реальные продажи чистого телефона: обмен, проданные, приманки,
        # аренда (цена за день), аксессуары/запчасти, заблокированные iCloud,
        # реплики, дефектные («требуется ремонт») и рефы — в статистику цен не идут.
        flags = extract_flags(title, description, str(row.get("condition") or ""))
        if (
            flags.exchange_only
            or flags.is_sold
            or flags.price_bait
            or flags.is_accessory
            or flags.is_parts
            or flags.is_locked
            or flags.is_rental
            or flags.is_fake
            or flags.is_refurb
        ):
            continue
        brands[config.brand] = brands.get(config.brand, 0) + 1
        group = groups.setdefault(
            config.label,
            {
                "label": config.label,
                "brand": config.brand,
                "model": config.model,
                "storage_gb": config.storage_gb,
                "all_prices": [],
                "by_city": {},
                "sample_url": "",
                "photo": "",
            },
        )
        price = float(row.get("price") or 0)
        city = str(row.get("city") or "").strip()
        city_norm = _norm_city(city)
        photo = group["photo"]
        if not photo:
            photos = _listing_photos(row)
            photo = photos[0] if photos else ""
            group["photo"] = photo
        if not group["sample_url"] and row.get("url"):
            group["sample_url"] = _safe_avito_url(row.get("url"))
        # Реальный рабочий смартфон не может стоить меньше 1000 ₽ —
        # это «цена в тысячах», аренда за день или приманка.
        if price < 1000:
            continue
        group["all_prices"].append(price)
        if not city_norm:
            continue
        entry = group["by_city"].setdefault(city_norm, {"name": city, "prices": [], "photo": ""})
        entry["prices"].append(price)
        if not entry["photo"] and photo:
            entry["photo"] = photo

    items = []
    for group in groups.values():
        if not group["all_prices"]:
            continue
        # Города с одинаковой нормализованной записью объединяем.
        cities = {key: value for key, value in group["by_city"].items() if value["prices"]}
        model_key = _match_norm(group["model"]).strip()
        items.append(
            {
                "label": group["label"],
                "brand": group["brand"],
                "model": group["model"],
                "storage_gb": group["storage_gb"],
                "all_prices": group["all_prices"],
                "by_city": cities,
                "cities_total": len(cities),
                "sample_url": group["sample_url"],
                "photo": group["photo"],
                "model3d": CATALOG_3D.get(model_key, ""),
            }
        )
    items.sort(key=lambda item: (-len(item["all_prices"]), item["label"]))
    data = {
        "total_listings": len(rows),
        "brands": [{"name": name, "count": count} for name, count in sorted(brands.items(), key=lambda kv: -kv[1])],
        "models": items,
    }
    if sha:
        try:
            tmp = CATALOG_CACHE_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps({"live_sha": sha, "cache_version": CACHE_VERSION, "data": data}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            tmp.replace(CATALOG_CACHE_FILE)
        except OSError:
            pass
    with _CATALOG_LOCK:
        _CATALOG_CACHE["key"] = cache_key
        _CATALOG_CACHE["data"] = data
    return data


def _build_catalog(params: dict) -> dict:
    brand_filter = str((params.get("brand") or [""])[0] or "").strip().lower()
    text_filter = _match_norm(str((params.get("q") or [""])[0] or "")).strip()
    city_raw = str((params.get("city") or [""])[0] or "").strip()[:80]
    city_norm = _norm_city(city_raw) if city_raw else ""
    try:
        limit = max(1, min(2000, int((params.get("limit") or ["800"])[0])))
    except (TypeError, ValueError):
        limit = 800
    base = _catalog_base()
    models = []
    matched_city_name = ""
    for item in base["models"]:
        if brand_filter and item["brand"].lower() != brand_filter:
            continue
        if text_filter and text_filter not in _match_norm(item["label"]):
            continue
        if city_norm:
            entry = item["by_city"].get(city_norm)
            if not entry:
                continue
            stats = _price_stats(entry["prices"])
            if not stats:
                continue
            count, min_price, median_price = stats
            cities_count = 1
            photo = entry["photo"] or item["photo"]
            matched_city_name = matched_city_name or entry["name"]
        else:
            stats = _price_stats(item["all_prices"])
            if not stats:
                continue
            count, min_price, median_price = stats
            cities_count = item["cities_total"]
            photo = item["photo"]
        models.append(
            {
                "label": item["label"],
                "brand": item["brand"],
                "model": item["model"],
                "storage_gb": item["storage_gb"],
                "count": count,
                "min_price": min_price,
                "median_price": median_price,
                # Мало чистых объявлений — медиана по 1–2 лотам ненадёжна,
                # в интерфейсе показываем «мало данных» вместо цены.
                "low_confidence": count < LOW_CONFIDENCE_COUNT,
                "cities": cities_count,
                "sample_url": item["sample_url"],
                "photo": photo,
                "model3d": item["model3d"],
            }
        )
    models.sort(key=lambda entry: (-entry["count"], entry["label"]))
    return {
        "total_listings": base["total_listings"],
        "brands": base["brands"],
        "city": matched_city_name,
        "models": models[:limit],
        "models_total": len(models),
    }


def _exchange_cities(rows: list) -> list[str]:
    counts: dict[str, int] = {}
    for row in rows:
        name = str(row.get("city") or "").strip()
        if name and len(name) <= 60:
            counts[name] = counts.get(name, 0) + 1
    return [name for name, _ in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:400]]


_DELIVERY_AVITO_RE = re.compile(r"авито[\s-]*доставк|доставка\s+авито|через\s+авито")
_DELIVERY_SHIP_RE = re.compile(r"доставк|отправл|отправлю|сдэк|сдек|boxberry|\bdpd\b|курьер|почт[аоу]|почтой")
_DELIVERY_PICKUP_RE = re.compile(r"самовывоз|встреч|лично|осмотр|показ\b")


def _delivery_info(listing) -> dict:
    """Определяет по описанию, возможна ли доставка / Авито Доставка / самовывоз."""
    text = f"{listing.title} {listing.description}".lower().replace("ё", "е")
    avito = bool(_DELIVERY_AVITO_RE.search(text))
    ship = bool(_DELIVERY_SHIP_RE.search(text))
    pickup = bool(_DELIVERY_PICKUP_RE.search(text))
    if avito:
        label = "Авито Доставка"
    elif ship:
        label = "Доставка"
    else:
        label = ""
    if pickup:
        label = f"{label} · самовывоз" if label else "Самовывоз / встреча"
    return {"available": bool(avito or ship), "avito": avito, "ship": ship, "pickup": pickup, "label": label or "Не указана"}


def _price_drop_info(listing) -> tuple[int | None, int | None]:
    """Если в истории сбора была цена выше текущей — возвращает (было, снижение)."""
    extra = listing.extra if isinstance(listing.extra, dict) else {}
    try:
        before = int(float(extra.get("price_before") or 0))
    except (TypeError, ValueError):
        before = 0
    price = int(listing.price or 0)
    if before > price > 0:
        return before, before - price
    return None, None


def _short_deal(deal) -> dict:
    """Компактное представление лота для сравнения и топа возможностей."""
    listing = deal.listing
    extra = listing.extra if isinstance(listing.extra, dict) else {}
    photos = _listing_photos(extra)
    market = round(deal.adjusted_market or deal.market_base or 0) or None
    costs = round(deal.costs or 0)
    price_before, price_drop = _price_drop_info(listing)
    return {
        "id": str(listing.id),
        "config": deal.config.label if deal.config else listing.title,
        "title": listing.title,
        "price": int(listing.price or 0),
        "price_before": price_before,
        "price_drop": price_drop,
        "market": market,
        "market_base": round(deal.market_base or 0) or None,
        "profit": round(deal.profit) if deal.profit is not None else None,
        "roi": round(float(deal.roi), 4) if deal.roi is not None else None,
        "invested": int(listing.price or 0) + costs,
        "tier": deal.tier,
        "score": round(deal.score or 0),
        "risk_level": deal.risk_level,
        "skip_reason": str(deal.skip_reason or ""),
        "condition": str(extra.get("condition") or "Б/у"),
        "seller_rating": listing.seller_rating,
        "seller_reviews": listing.seller_reviews,
        "city": listing.city,
        "delivery": _delivery_info(listing),
        "battery_pct": deal.flags.battery_pct,
        "has_box": bool(deal.flags.has_box),
        "is_esim_only": bool(deal.flags.is_esim_only),
        "is_refurb": bool(deal.flags.is_refurb),
        "savings_pct": round((1 - listing.price / market) * 100) if market and listing.price else None,
        "photo": photos[0] if photos else "",
        "photos": len(photos),
        "url": listing.url,
        "description": (listing.description or "")[:220],
    }


def _deal_payload(deal) -> dict:
    data = deal.to_dict()
    photos = _listing_photos(deal.listing.extra)
    if photos and isinstance(data.get("listing"), dict):
        data["listing"]["photo"] = photos[0]
        data["listing"]["photos"] = photos
    data["delivery"] = _delivery_info(deal.listing)
    price_before, price_drop = _price_drop_info(deal.listing)
    data["price_before"] = price_before
    data["price_drop"] = price_drop
    return data


def _condition_text(deal) -> str:
    extra = deal.listing.extra if isinstance(deal.listing.extra, dict) else {}
    return str(extra.get("condition") or "").strip().lower().replace("ё", "е")


def _condition_rank(deal) -> int:
    """Состояние для перепродажи: 4 — отличное/как новое, 3 — хорошее или б/у,
    2 — удовлетворительное/неизвестное, 1 — ремонт/запчасти/плохое, 0 — новый запечатанный."""
    cond = _condition_text(deal)
    if deal.flags.is_new_sealed or cond.startswith("нов") or "запечатан" in cond:
        return 0
    if any(word in cond for word in ("запчаст", "ремонт", "плох", "не работает", "битый", "разбит")):
        return 1
    text = " ".join(
        [cond, str(deal.listing.title or ""), str(deal.listing.description or "")]
    ).lower().replace("ё", "е")
    excellent_hint = any(word in text for word in ("отличн", "как нов", "идеальн", "состояние нов"))
    if "отличн" in cond:
        return 4
    if "удовлетвор" in cond:
        return 2
    if any(word in cond for word in ("хорош", "б/у", "бу", "б у")):
        return 4 if excellent_hint else 3
    if excellent_hint:
        return 4
    return 2


# Небольшая надбавка к доходу при отборе: «Отличное» и «Хорошее/Б/у» идут раньше
# удовлетворительных лотов, даже если у последних доход чуть выше.
_CONDITION_BONUS = {4: 4000.0, 3: 2000.0, 2: 0.0, 1: -4000.0, 0: -20000.0}


def _resale_score(deal) -> float:
    """Оценка лота для подборки: доход + бонус за хорошее б/у состояние."""
    bonus = _CONDITION_BONUS.get(_condition_rank(deal), 0.0)
    return float(deal.profit or 0) + bonus


def _quality_deal(deal) -> bool:
    """Годный для подбора лот: распознанная модель, не аксессуар, не реплика,
    не новый запечатанный и не «под ремонт/запчасти»."""
    if deal.config is None:
        return False
    if (
        deal.flags.is_accessory
        or deal.flags.is_parts
        or deal.flags.is_locked
        or deal.flags.is_rental
        or deal.flags.is_fake
        or deal.flags.exchange_only
        or deal.flags.is_sold
        or deal.flags.price_bait
        or deal.flags.is_new_sealed
    ):
        return False
    if _condition_rank(deal) <= 1:
        return False
    return int(deal.listing.price or 0) >= 3000


def _deal_matches(deal, tokens: list[str]) -> bool:
    if not tokens:
        return True
    listing = deal.listing
    if deal.config is not None:
        # Для распознанных моделей ищем только по распознанной модели (бренд + модель + память).
        # Заголовок и описание могут содержать «обмен на…», «iPhone 16 Pro» и прочий шум —
        # из-за него запрос «vivo x300» раньше показывал чужие телефоны.
        haystack = _match_norm(deal.config.label)
    else:
        haystack = _match_norm(" ".join([listing.title, listing.description, listing.city]))
    return all(token in haystack for token in tokens)


def _bounded(value: object, default: float, minimum: float, maximum: float) -> float:
    if value is None:
        return default
    result = float(value)
    if result < minimum or result > maximum:
        raise ValueError(f"Настройка вне диапазона {minimum}–{maximum}")
    return result


def _parse_settings(raw: object) -> Settings:
    if not isinstance(raw, dict):
        return Settings()
    return Settings(
        min_roi=_bounded(raw.get("min_roi"), 0.12, 0.0, 2.0),
        min_profit=_bounded(raw.get("min_profit"), 5000.0, 0.0, 1_000_000.0),
        min_samples=int(_bounded(raw.get("min_samples"), 4, 1, 100)),
    )


def _load_sample_rows() -> list[dict]:
    data = json.loads(SAMPLE_FILE.read_text(encoding="utf-8"))
    return data["listings"] if isinstance(data, dict) else data


def _load_live_doc() -> dict:
    try:
        doc = json.loads(LIVE_FILE.read_text(encoding="utf-8"))
        if isinstance(doc, dict) and isinstance(doc.get("listings"), list):
            return doc
    except (OSError, json.JSONDecodeError):
        pass
    return {"meta": {}, "listings": []}


def _load_live_rows() -> list[dict]:
    return [row for row in _load_live_doc().get("listings", []) if isinstance(row, dict)]


_DEALS_LOCK = threading.Lock()
_DEALS_CACHE: dict = {"key": None, "deals": None, "sha": ""}
_SHA_LOCK = threading.Lock()
_SHA_CACHE: dict = {"key": None, "sha": ""}


def _live_file_key() -> tuple[int, int] | None:
    try:
        stat = LIVE_FILE.stat()
    except OSError:
        return None
    return (stat.st_mtime_ns, stat.st_size)


_LIVE_SUMMARY_LOCK = threading.Lock()
_LIVE_SUMMARY_CACHE: dict = {"key": None, "data": None}


def _refresh_live_summary(meta: dict, count: int) -> None:
    """Сохраняет маленькую сводку базы после записи avito_live.json."""
    key = _live_file_key()
    data = {"count": int(count), "meta": dict(meta or {})}
    with _LIVE_SUMMARY_LOCK:
        _LIVE_SUMMARY_CACHE.update({"key": key, "data": data})
    if key is None:
        return
    try:
        _save_json_file(LIVE_SUMMARY_FILE, {"key": list(key), "meta": data["meta"], "count": data["count"]})
    except OSError:
        pass


def _live_summary() -> dict:
    """meta и число лотов живой базы без полного разбора 29-МБ JSON."""
    key = _live_file_key()
    if key is None:
        return {"count": 0, "meta": {}}
    with _LIVE_SUMMARY_LOCK:
        if _LIVE_SUMMARY_CACHE["key"] == key and _LIVE_SUMMARY_CACHE["data"]:
            return _LIVE_SUMMARY_CACHE["data"]
    saved = _load_json_file(LIVE_SUMMARY_FILE, {})
    if isinstance(saved, dict) and saved.get("key") == list(key) and isinstance(saved.get("meta"), dict):
        data = {"count": int(saved.get("count") or 0), "meta": saved["meta"]}
        with _LIVE_SUMMARY_LOCK:
            _LIVE_SUMMARY_CACHE.update({"key": key, "data": data})
        return data
    live = _load_live_doc()
    meta = live.get("meta") if isinstance(live.get("meta"), dict) else {}
    data = {"count": len(live.get("listings") or []), "meta": meta}
    with _LIVE_SUMMARY_LOCK:
        _LIVE_SUMMARY_CACHE.update({"key": key, "data": data})
    try:
        _save_json_file(LIVE_SUMMARY_FILE, {"key": list(key), "meta": meta, "count": data["count"]})
    except OSError:
        pass
    return data


def _live_sha() -> str:
    """SHA-256 файла живой базы — ключ для дисковых кэшей разбора и каталога."""
    key = _live_file_key()
    if key is None:
        return ""
    with _SHA_LOCK:
        if _SHA_CACHE["key"] == key and _SHA_CACHE["sha"]:
            return _SHA_CACHE["sha"]
    digest = hashlib.sha256()
    try:
        with LIVE_FILE.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError:
        return ""
    sha = digest.hexdigest()
    with _SHA_LOCK:
        _SHA_CACHE["key"] = key
        _SHA_CACHE["sha"] = sha
    return sha


def _load_deals_disk_cache(sha: str) -> list | None:
    if not sha or not DEALS_CACHE_FILE.is_file():
        return None
    try:
        with DEALS_CACHE_FILE.open("rb") as fh:
            doc = pickle.load(fh)
    except Exception:
        return None
    if (
        not isinstance(doc, dict)
        or doc.get("live_sha") != sha
        or doc.get("version") != CACHE_VERSION
        or not isinstance(doc.get("deals"), list)
    ):
        return None
    deals = doc["deals"]
    if deals and not isinstance(deals[0], Deal):
        return None
    return deals


def _save_deals_disk_cache(sha: str, deals: list) -> None:
    if not sha:
        return
    try:
        tmp = DEALS_CACHE_FILE.with_suffix(".tmp")
        with tmp.open("wb") as fh:
            pickle.dump({"live_sha": sha, "version": CACHE_VERSION, "deals": deals}, fh, protocol=pickle.HIGHEST_PROTOCOL)
        tmp.replace(DEALS_CACHE_FILE)
    except OSError:
        pass


def _live_deals() -> list:
    """Разбор всей живой базы: память + дисковый кэш по SHA-256 файла базы.

    На медленном хостинге первый разбор 18 000 лотов занимает десятки секунд,
    поэтому результат сохраняется в data/deals_cache.json и переживает перезапуск.
    """
    cache_key = _live_file_key()
    if cache_key is None:
        return []
    with _DEALS_LOCK:
        if _DEALS_CACHE["key"] == cache_key and _DEALS_CACHE["deals"] is not None:
            return _DEALS_CACHE["deals"]
    sha = _live_sha()
    cached = _load_deals_disk_cache(sha)
    if cached is not None:
        with _DEALS_LOCK:
            _DEALS_CACHE.update({"key": cache_key, "deals": cached, "sha": sha})
        return cached
    with _WARM_LOCK:
        with _DEALS_LOCK:
            if _DEALS_CACHE["key"] == cache_key and _DEALS_CACHE["deals"] is not None:
                return _DEALS_CACHE["deals"]
        cached = _load_deals_disk_cache(sha)
        if cached is not None:
            with _DEALS_LOCK:
                _DEALS_CACHE.update({"key": cache_key, "deals": cached, "sha": sha})
            return cached
        rows = _load_live_rows()
        deals = analyze_listings([Listing.from_dict(row) for row in rows], Settings()) if rows else []
        if deals:
            _save_deals_disk_cache(sha, deals)
        with _DEALS_LOCK:
            _DEALS_CACHE.update({"key": cache_key, "deals": deals, "sha": sha})
        return deals


_UPDATE_LOCK = threading.Lock()
_UPDATE_STATUS: dict = {}


def _invalidate_base_caches() -> None:
    for cache_path in (DEALS_CACHE_FILE, CATALOG_CACHE_FILE):
        try:
            cache_path.unlink()
        except OSError:
            pass
    with _DEALS_LOCK:
        _DEALS_CACHE.update({"key": None, "deals": None, "sha": ""})
    with _CATALOG_LOCK:
        _CATALOG_CACHE.update({"key": None, "data": None})
    with _SHA_LOCK:
        _SHA_CACHE.update({"key": None, "sha": ""})
    with _CITIES_LOCK:
        _CITIES_CACHE.update({"key": None, "data": None})


def _update_status() -> dict:
    with _UPDATE_LOCK:
        return dict(_UPDATE_STATUS)


def _update_snapshot_status(**values) -> None:
    with _UPDATE_LOCK:
        _UPDATE_STATUS.update(values)
    try:
        doc = _load_json_file(SNAPSHOT_STATUS_FILE, {})
        if not isinstance(doc, dict):
            doc = {}
        doc.update(values)
        _save_json_file(SNAPSHOT_STATUS_FILE, doc)
    except OSError:
        pass


_PENDING_LOCK = threading.Lock()
_PENDING_EVENT = threading.Event()
_PENDING_CANDIDATES: set[str] = set()
_PENDING_STATE: dict = {}


def _schedule_update(candidate_ids: set[str], now: str, source: str, limit: int = 5, total: int | None = None) -> None:
    """Ставит фоновое обновление кэшей и алертов; серия быстрых инжестов склеивается в один пересчёт."""
    with _PENDING_LOCK:
        _PENDING_CANDIDATES.update(candidate_ids or set())
        _PENDING_STATE.update(
            {
                "now": now,
                "source": source,
                "limit": max(int(limit or 0), int(_PENDING_STATE.get("limit") or 0)),
            }
        )
        if total is not None:
            _PENDING_STATE["total"] = total
    _PENDING_EVENT.set()


def _update_worker_loop() -> None:
    """Единственный фоновый работник: ждёт пачку изменений, пересчитывает кэши, шлёт алерты."""
    while True:
        _PENDING_EVENT.wait()
        time.sleep(2.5)
        with _PENDING_LOCK:
            candidates = set(_PENDING_CANDIDATES)
            _PENDING_CANDIDATES.clear()
            state = dict(_PENDING_STATE)
            _PENDING_STATE.update({"limit": 0})
            _PENDING_EVENT.clear()
        now = state.get("now") or datetime.now(timezone.utc).isoformat(timespec="seconds")
        source = str(state.get("source") or "monitor")
        status: dict = {"source": source, "at": now}
        if state.get("total") is not None:
            status["total"] = state["total"]
        _update_snapshot_status(warming=True, alerts=0, finished_at=None, error=None, **status)
        try:
            _post_update_work(candidates, now, source, limit=int(state.get("limit") or 5))
        except Exception as exc:  # noqa: BLE001
            print("update worker failed:", str(exc)[:200])
            _update_snapshot_status(warming=False, error=str(exc)[:200])


def _post_update_work(candidate_ids: set[str], now: str, source: str = "upload", limit: int = 5) -> None:
    """После изменения базы: каталог → разбор → алерты в канал → наблюдения.

    Каждый тяжёлый шаг сам берёт _WARM_LOCK только на время своего пересчёта,
    поэтому сайт не «замирает» на всё время фонового обновления.
    """
    started = time.time()
    _update_snapshot_status(warming=True, alerts=0, finished_at=None, error=None)
    try:
        try:
            _catalog_base()
        except Exception as exc:  # noqa: BLE001
            print("warm catalog failed:", str(exc)[:200])
        try:
            _cities_payload()
        except Exception as exc:  # noqa: BLE001
            print("warm cities failed:", str(exc)[:200])
        deals = _live_deals()
        created: list[dict] = []
        if candidate_ids:
            try:
                created = _emit_alerts_from_deals(deals, candidate_ids, now, limit=limit)
            except Exception as exc:  # noqa: BLE001
                print("alerts failed:", str(exc)[:200])
            try:
                _notify_watchlist(deals, candidate_ids, now)
            except Exception as exc:  # noqa: BLE001
                print("watchlist notify failed:", str(exc)[:200])
        _update_snapshot_status(
            warming=False,
            finished_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            alerts=len(created),
            duration=round(time.time() - started, 1),
            error=None,
        )
    except Exception as exc:  # noqa: BLE001
        _update_snapshot_status(warming=False, error=str(exc)[:200])


def _safe_avito_url(value: object) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    try:
        parsed = urlparse(raw)
    except ValueError:
        return ""
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not (host == "avito.ru" or host.endswith(".avito.ru")):
        return ""
    return f"https://{parsed.netloc}{parsed.path}"


def _safe_avito_image(value: object) -> str:
    """Разрешаем только https-картинки с CDN Авито (*.img.avito.st)."""
    raw = str(value or "").strip()
    if not raw or len(raw) > 700:
        return ""
    try:
        parsed = urlparse(raw)
    except ValueError:
        return ""
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not (host == "img.avito.st" or host.endswith(".img.avito.st")):
        return ""
    return raw


def _listing_photos(row: object, limit: int = 4) -> list[str]:
    if not isinstance(row, dict):
        return []
    result: list[str] = []
    source = row.get("photos")
    candidates = list(source) if isinstance(source, list) else []
    candidates.append(row.get("photo"))
    for value in candidates:
        url = _safe_avito_image(value)
        if url and url not in result:
            result.append(url)
        if len(result) >= limit:
            break
    return result


JOURNAL_STATUSES = {"bought", "repair", "selling", "sold", "canceled"}


def _int_price(value: object, default: int | None = None) -> int | None:
    if value is None or value == "":
        return default
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError):
        return default
    return max(0, min(100_000_000, number))


def _journal_item_payload(item: dict) -> dict:
    buy = _int_price(item.get("buy_price"), 0) or 0
    extra = _int_price(item.get("extra_costs"), 0) or 0
    sell = _int_price(item.get("sell_price"), None)
    status = str(item.get("status") or "bought")
    if status not in JOURNAL_STATUSES:
        status = "bought"
    invested = buy + extra
    profit = (sell - invested) if (status == "sold" and sell is not None) else None
    roi = (profit / invested) if (profit is not None and invested > 0) else None
    return {
        "id": str(item.get("id") or ""),
        "title": str(item.get("title") or "")[:160],
        "buy_price": buy,
        "extra_costs": extra,
        "sell_price": sell,
        "status": status,
        "city": str(item.get("city") or "")[:60],
        "note": str(item.get("note") or "")[:500],
        "created_at": item.get("created_at"),
        "updated_at": item.get("updated_at"),
        "sold_at": item.get("sold_at"),
        "invested": invested,
        "profit": profit,
        "roi": roi,
    }


def _journal_summary(items: list[dict]) -> dict:
    active = [x for x in items if x["status"] not in ("sold", "canceled")]
    sold = [x for x in items if x["status"] == "sold"]
    profit_total = sum(x["profit"] or 0 for x in sold if x.get("profit") is not None)
    invested = sum(x["invested"] for x in active)
    return {
        "total": len(items),
        "active": len(active),
        "sold": len(sold),
        "profit_total": int(profit_total),
        "avg_profit": int(round(profit_total / len(sold))) if sold else 0,
        "invested": int(invested),
    }


def _watch_item_payload(item: dict) -> dict:
    return {
        "id": str(item.get("id") or ""),
        "query": str(item.get("query") or "")[:120],
        "max_price": _int_price(item.get("max_price"), 0) or 0,
        "city": str(item.get("city") or "")[:80],
        "created_at": item.get("created_at"),
    }


def _watch_matches(deal, tokens: list[str], max_price: float, city_norm: str) -> bool:
    if deal.tier == "SKIP" or deal.config is None:
        return False
    flags = deal.flags
    if (
        flags.exchange_only
        or flags.is_sold
        or flags.price_bait
        or flags.is_accessory
        or flags.is_parts
        or flags.is_locked
        or flags.is_rental
        or flags.is_fake
    ):
        return False
    # В уведомлениях — только б/у в хорошем или отличном состоянии (без новых запечатанных).
    if _condition_rank(deal) < 3:
        return False
    price = float(deal.listing.price or 0)
    if price <= 0:
        return False
    if max_price and price > max_price:
        return False
    if city_norm and _norm_city(deal.listing.city) != city_norm:
        return False
    return _deal_matches(deal, tokens)


def _watch_match_payload(deal) -> dict:
    return {
        "id": str(deal.listing.id),
        "title": deal.config.label if deal.config else deal.listing.title,
        "price": deal.listing.price,
        "market": deal.adjusted_market or deal.market_base,
        "profit": deal.profit,
        "roi": deal.roi,
        "city": deal.listing.city or "",
        "url": _safe_avito_url(deal.listing.url),
        "tier": deal.tier,
        "score": deal.score,
    }


def _load_json_file(path: Path, default):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value
    except (OSError, json.JSONDecodeError):
        return default


def _save_json_file(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


_CITY_SLUGS = {
    "moskva": "Москва", "sankt-peterburg": "Санкт-Петербург", "spb": "Санкт-Петербург",
    "ekaterinburg": "Екатеринбург", "novosibirsk": "Новосибирск", "kazan": "Казань",
    "nizhniy_novgorod": "Нижний Новгород", "chelyabinsk": "Челябинск", "samara": "Самара",
    "omsk": "Омск", "rostov-na-donu": "Ростов-на-Дону", "ufa": "Уфа",
    "krasnoyarsk": "Красноярск", "voronezh": "Воронеж", "perm": "Пермь",
    "volgograd": "Волгоград", "krasnodar": "Краснодар", "saratov": "Саратов",
    "tyumen": "Тюмень", "tolyatti": "Тольятти", "izhevsk": "Ижевск", "barnaul": "Барнаул",
    "irkutsk": "Иркутск", "khabarovsk": "Хабаровск", "vladivostok": "Владивосток",
    "yaroslavl": "Ярославль", "makhachkala": "Махачкала", "tomsk": "Томск",
    "orenburg": "Оренбург", "kemerovo": "Кемерово", "novokuznetsk": "Новокузнецк",
    "ryazan": "Рязань", "astrakhan": "Астрахань", "penza": "Пенза", "lipetsk": "Липецк",
    "kirov": "Киров", "cheboksary": "Чебоксары", "kaliningrad": "Калининград",
    "tula": "Тула", "kursk": "Курск", "sochi": "Сочи", "stavropol": "Ставрополь",
    "ulyanovsk": "Ульяновск", "tver": "Тверь", "bryansk": "Брянск", "ivanovo": "Иваново",
    "belgorod": "Белгород", "surgut": "Сургут", "vladimir": "Владимир",
    "nizhniy_tagil": "Нижний Тагил", "himki": "Химки", "mytischi": "Мытищи",
    "balashikha": "Балашиха", "podolsk": "Подольск", "korolyov": "Королёв",
    "lyubertsy": "Люберцы", "krasnogorsk": "Красногорск", "dmitrov": "Дмитров",
    "odintsovo": "Одинцово", "khimki": "Химки", "peterburg": "Санкт-Петербург",
    "petrozavodsk": "Петрозаводск", "taganrog": "Таганрог", "shakhty": "Шахты",
    "volgorechensk": "Волгореченск", "novorossiysk": "Новороссийск",
    "simferopol": "Симферополь", "sevastopol": "Севастополь", "pyatigorsk": "Пятигорск",
    "kamen-na-obi": "Камень-на-Оби", "novocherkassk": "Новочеркасск", "ulan-ude": "Улан-Удэ",
    "kirovo-chepetsk": "Кирово-Чепецк", "biysk": "Бийск", "pskov": "Псков",
    "nizhnevartovsk": "Нижневартовск", "staryy-oskol": "Старый Оскол", "murmansk": "Мурманск",
    "kirovskaya_oblast_kirov": "Киров", "nizhnekamsk": "Нижнекамск", "engels": "Энгельс",
    "sharya": "Шарья", "novomoskovsk": "Новомосковск", "dzerzhinsk": "Дзержинск",
    "orsk": "Орск", "angarsk": "Ангарск", "sterlitamak": "Стерлитамак",
    "yoshkar-ola": "Йошкар-Ола", "rybinsk": "Рыбинск", "komarovo": "Комарово",
    "armavir": "Армавир", "podolsk": "Подольск", "abakan": "Абакан",
    "norilsk": "Норильск", "syktyvkar": "Сыктывкар", "noyabrsk": "Ноябрьск",
    "novyy-urengoy": "Новый Уренгой", "salavat": "Салават", "volzhskiy": "Волжский",
    "zlatoust": "Златоуст", "mytischi": "Мытищи", "pushkino": "Пушкино",
    "schelkovo": "Щёлково", "elektrostal": "Электросталь", "zhukovskiy": "Жуковский",
    "domodedovo": "Домодедово", "krasnogorsk": "Красногорск", "noginsk": "Ногинск",
    "orekhovo-zuevo": "Орехово-Зуево", "serpukhov": "Серпухов", "kolomna": "Коломна",
    "ramenskoye": "Раменское", "voskresensk": "Воскресенск", "leninskiy": "Ленинский",
    "kotelniki": "Котельники", "reutov": "Реутов", "dolgoprudnyy": "Долгопрудный",
    "lobnya": "Лобня", "vidnoye": "Видное", "chekhov": "Чехов", "smolensk": "Смоленск",
    "kudrovo": "Кудрово", "magnitogorsk": "Магнитогорск", "novyy-urengoy": "Новый Уренгой",
    "kostroma": "Кострома", "balashiha": "Балашиха", "cherepovets": "Череповец",
    "habarovsk": "Хабаровск", "chita": "Чита", "yakutsk": "Якутск", "vologda": "Вологда",
    "kursk": "Курск", "orenburg": "Оренбург", "tambov": "Тамбов", "saransk": "Саранск",
    "yoshkar_ola": "Йошкар-Ола", "stavropol": "Ставрополь", "nalchik": "Нальчик",
    "vladikavkaz": "Владикавказ", "groznyy": "Грозный", "murmansk": "Мурманск",
    "arkhangelsk": "Архангельск", "petrozavodsk": "Петрозаводск", "pskov": "Псков",
    "velikiy-novgorod": "Великий Новгород", "kaluga": "Калуга", "ryazan": "Рязань",
    "tula": "Тула", "orel": "Орёл", "lipetsk": "Липецк", "voronezh": "Воронеж",
    "belgorod": "Белгород", "bryansk": "Брянск", "kursk": "Курск", "tambov": "Тамбов",
}


def _city_from_url(url: str) -> str:
    if not url:
        return ""
    try:
        segments = [part for part in urlparse(url).path.split("/") if part]
    except ValueError:
        return ""
    slug = segments[0].lower() if segments else ""
    if not slug or slug in ("all", "rossiya"):
        return ""
    key = slug.replace("_", "-")
    if key in _CITY_SLUGS:
        return _CITY_SLUGS[key]
    if slug in _CITY_SLUGS:
        return _CITY_SLUGS[slug]
    return " ".join(part.capitalize() for part in re.split(r"[_-]+", slug) if part)


_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _load_settings() -> dict:
    raw = _load_json_file(SETTINGS_FILE, {})
    settings = dict(DEFAULT_SETTINGS)
    if isinstance(raw, dict):
        for key in settings:
            if key in raw and raw[key] is not None:
                settings[key] = raw[key]
    try:
        settings["price_30"] = max(1, int(settings.get("price_30") or 149))
        settings["price_90"] = max(1, int(settings.get("price_90") or 399))
    except (TypeError, ValueError):
        settings["price_30"], settings["price_90"] = 149, 399
    for key in ("contact_telegram", "contact_whatsapp", "contact_vk", "card_number", "card_holder"):
        settings[key] = str(settings.get(key) or "").strip()
    settings["contact_telegram"] = settings["contact_telegram"].lstrip("@")
    for key in ("telegram_bot_token", "telegram_channel"):
        settings[key] = str(settings.get(key) or "").strip()
    channel = settings["telegram_channel"]
    if channel.startswith("http://") or channel.startswith("https://") or "t.me/" in channel:
        channel = re.sub(r"^https?://(t\.me|telegram\.me)/", "", channel).strip("/")
    settings["telegram_channel"] = ("@" + channel) if channel and not channel.startswith("@") and not channel.lstrip("-").isdigit() else channel
    settings["tg_digest_enabled"] = _as_bool(settings.get("tg_digest_enabled"), True)
    try:
        settings["tg_digest_minutes"] = max(15, min(1440, int(settings.get("tg_digest_minutes") or 120)))
    except (TypeError, ValueError):
        settings["tg_digest_minutes"] = 120
    try:
        settings["tg_digest_limit"] = max(1, min(10, int(settings.get("tg_digest_limit") or 3)))
    except (TypeError, ValueError):
        settings["tg_digest_limit"] = 3
    return settings


def _admin_settings_view() -> dict:
    view = dict(_load_settings())
    token = str(view.pop("telegram_bot_token", "") or "")
    view["telegram_token_set"] = bool(token)
    return view


def _telegram_config() -> tuple[str, str]:
    """Токен бота и канал: из настроек админки, иначе из переменных окружения."""
    settings = _load_settings()
    token = str(settings.get("telegram_bot_token") or "").strip() or TELEGRAM_BOT_TOKEN
    chat = str(settings.get("telegram_channel") or "").strip() or TELEGRAM_CHAT_ID
    return token, chat


def _telegram_configured() -> bool:
    token, chat = _telegram_config()
    return bool(token and chat)


def _public_config() -> dict:
    settings = _load_settings()
    return {
        "contact_telegram": settings["contact_telegram"],
        "contact_whatsapp": settings["contact_whatsapp"],
        "contact_vk": settings["contact_vk"],
        "card_number": settings["card_number"],
        "card_holder": settings["card_holder"],
        "price_30": settings["price_30"],
        "price_90": settings["price_90"],
    }


def _load_codes() -> dict:
    raw = _load_json_file(CODES_FILE, {})
    if isinstance(raw, dict) and isinstance(raw.get("codes"), dict):
        return raw["codes"]
    return {}


def _save_codes(codes: dict) -> None:
    _save_json_file(CODES_FILE, {"codes": codes})


def _generate_code(existing: dict) -> str:
    while True:
        code = "FS-" + "".join(secrets.choice(_CODE_ALPHABET) for _ in range(4)) + "-" + "".join(
            secrets.choice(_CODE_ALPHABET) for _ in range(4)
        )
        if code not in existing:
            return code


def _parse_iso(value: object) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except ValueError:
        return None


def _code_status(entry: dict) -> str:
    if entry.get("revoked"):
        return "revoked"
    if entry.get("used_by"):
        return "used"
    expires = _parse_iso(entry.get("expires_at"))
    if expires and expires <= datetime.now(timezone.utc):
        return "expired"
    return "active"


def _fmt_money(value: float | None) -> str:
    if value is None:
        return "—"
    amount = int(round(float(value)))
    sign = "−" if amount < 0 else ""
    return f"{sign}{abs(amount):,}".replace(",", " ") + " ₽"


def _format_alert(deal, kind: str) -> str:
    listing = deal.listing
    name = deal.config.label if deal.config else listing.title
    market = deal.adjusted_market or deal.market_base or 0
    discount = (1 - listing.price / market) * 100 if market else 0
    header = "🔥 НЕ УПУСТИТЕ — новый лот ниже рынка" if kind == "HOT" else "⚠️ НОВЫЙ ЛОТ — проверь вручную"
    price_before, _price_drop = _price_drop_info(listing)
    condition = _condition_text(deal)
    lines = [
        header,
        "",
        name,
        f"Цена: {_fmt_money(listing.price)}" + (f" (было {_fmt_money(price_before)})" if price_before else ""),
        f"Рынок: {_fmt_money(market)}" + (f" (−{discount:.0f}%)" if discount > 0 else ""),
        f"Доход после расходов: {'+' if (deal.profit or 0) >= 0 else '−'}{_fmt_money(abs(deal.profit or 0))} · ROI {(deal.roi or 0) * 100:.1f}%".replace(".", ","),
    ]
    if condition:
        lines.append(f"Состояние: {condition[:40]}")
    if deal.reasons:
        lines.append("")
        lines.append("Плюсы: " + "; ".join(deal.reasons[:4]))
    if deal.warnings:
        lines.append("Риски: " + "; ".join(deal.warnings[:4]))
    if listing.url:
        lines.append("")
        lines.append(f"Открыть на Авито: {listing.url}")
    lines.append("")
    lines.append("Проверяй телефон и продавца лично. Это ориентир, а не гарантия прибыли.")
    return "\n".join(lines)[:3900]


def _telegram_call(token: str, method: str, payload: dict, timeout: float = 10.0) -> dict:
    request = urllib.request.Request(
        f"{TELEGRAM_API_BASE}/bot{token}/{method}",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _send_telegram(
    text: str,
    url: str = "",
    chat_id: str | int | None = None,
    disable_preview: bool = False,
    button_text: str = "Открыть на Авито",
) -> tuple[bool, str]:
    token, channel = _telegram_config()
    target = chat_id if chat_id not in (None, "") else channel
    if not token or not target:
        return False, "not_configured"
    payload: dict = {
        "chat_id": target,
        "text": text,
        "disable_web_page_preview": bool(disable_preview),
    }
    if url:
        payload["reply_markup"] = {
            "inline_keyboard": [[{"text": button_text or "Открыть на Авито", "url": url}]]
        }
    try:
        data = _telegram_call(token, "sendMessage", payload, timeout=6)
        if data.get("ok"):
            return True, "ok"
        return False, str(data.get("description") or "telegram error")[:200]
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return False, str(exc)[:200]


TG_LOCK = threading.Lock()


def _load_tg_store() -> dict:
    doc = _load_json_file(TG_LINKS_FILE, {})
    if not isinstance(doc, dict):
        doc = {}
    for key in ("accounts", "codes", "bot"):
        if not isinstance(doc.get(key), dict):
            doc[key] = {}
    return doc


def _watch_chat_id(account_id: str) -> str | int | None:
    with TG_LOCK:
        store = _load_tg_store()
        entry = (store.get("accounts") or {}).get(account_id)
    if isinstance(entry, dict) and entry.get("chat_id") not in (None, ""):
        return entry.get("chat_id")
    return None


def _telegram_bot_username(token: str, refresh: bool = False) -> str:
    with TG_LOCK:
        store = _load_tg_store()
        cached = str((store.get("bot") or {}).get("username") or "")
    if cached and not refresh:
        return cached
    try:
        data = _telegram_call(token, "getMe", {}, timeout=8)
    except (urllib.error.URLError, OSError, ValueError):
        return ""
    username = str((data.get("result") or {}).get("username") or "") if data.get("ok") else ""
    if username:
        with TG_LOCK:
            store = _load_tg_store()
            store.setdefault("bot", {})["username"] = username
            _save_json_file(TG_LINKS_FILE, store)
    return username


def _format_watch_alert(deal, item: dict) -> str:
    listing = deal.listing
    name = deal.config.label if deal.config else listing.title
    market = deal.adjusted_market or deal.market_base or 0
    lines = [
        "Наблюдение FlipScope",
        "",
        name,
        f"Цена: {_fmt_money(listing.price)}" + (f" · рынок {_fmt_money(market)}" if market else ""),
        f"Доход: {'+' if (deal.profit or 0) >= 0 else '−'}{_fmt_money(abs(deal.profit or 0))} · ROI {((deal.roi or 0) * 100):.1f}%".replace(".", ","),
    ]
    if listing.city:
        lines.append(f"Город: {listing.city}")
    if item.get("max_price"):
        lines.append(f"Твой лимит: до {_fmt_money(item.get('max_price'))}")
    if listing.url:
        lines += ["", f"Открыть на Авито: {listing.url}"]
    lines += ["", f"Сайт: {PUBLIC_BASE_URL}"]
    return "\n".join(lines)[:3900]


def _emit_alerts_from_deals(deals: list, candidate_ids: set[str], now: str, limit: int = 6) -> list[dict]:
    """Алерты по новым лотам и упавшим ценам: запись в alerts.json + отправка в Telegram-канал."""
    if not candidate_ids or not ALERT_TIERS or os.environ.get("FLIPSCOPE_INGEST_ALERTS", "1") == "0":
        return []
    candidates = [
        d
        for d in deals
        if str(d.listing.id) in candidate_ids
        and d.tier in ALERT_TIERS
        and _condition_rank(d) >= 3
    ]
    if not candidates:
        return []
    candidates.sort(key=lambda d: (-_resale_score(d), -float(d.score or 0)))
    alert_state = _load_json_file(ALERT_STATE_FILE, {})
    if not isinstance(alert_state, dict):
        alert_state = {}
    alerts = _load_json_file(ALERTS_FILE, [])
    if not isinstance(alerts, list):
        alerts = []
    recent_alert_keys = {
        (str(a.get("title") or ""), a.get("price"), str(a.get("city") or ""))
        for a in alerts
        if isinstance(a, dict)
    }
    created: list[dict] = []
    for deal in candidates:
        if len(created) >= max(1, limit):
            break
        lid = str(deal.listing.id)
        previous = alert_state.get(lid) if isinstance(alert_state.get(lid), dict) else None
        if previous and previous.get("tier") == deal.tier and float(previous.get("price") or 0) <= float(deal.listing.price):
            continue
        alert_key = (
            str(deal.config.label if deal.config else deal.listing.title),
            deal.listing.price,
            str(deal.listing.city or ""),
        )
        if alert_key in recent_alert_keys:
            continue
        message = _format_alert(deal, deal.tier)
        sent, telegram_status = _send_telegram(message, deal.listing.url)
        record = {
            "id": lid,
            "kind": deal.tier,
            "title": deal.config.label if deal.config else deal.listing.title,
            "price": deal.listing.price,
            "market": deal.adjusted_market or deal.market_base,
            "profit": deal.profit,
            "roi": deal.roi,
            "risk": deal.risk_level,
            "url": deal.listing.url,
            "city": deal.listing.city,
            "message": message,
            "created_at": now,
            "telegram": {"sent": sent, "status": telegram_status},
        }
        alerts.insert(0, record)
        created.append(record)
        recent_alert_keys.add(alert_key)
        alert_state[lid] = {"tier": deal.tier, "price": deal.listing.price, "alerted_at": now}
    if created:
        _save_json_file(ALERTS_FILE, alerts[:100])
        _save_json_file(ALERT_STATE_FILE, alert_state)
    return created


_TG_DIGEST_LOCK = threading.Lock()


def _tg_digest_status() -> dict:
    settings = _load_settings()
    state = _load_json_file(TG_DIGEST_STATE_FILE, {})
    if not isinstance(state, dict):
        state = {}
    return {
        "enabled": bool(settings.get("tg_digest_enabled", True)),
        "minutes": int(settings.get("tg_digest_minutes") or 120),
        "limit": int(settings.get("tg_digest_limit") or 3),
        "last_sent_at": str(state.get("last_sent_at") or ""),
        "last_check_at": str(state.get("last_check_at") or ""),
        "last_count": int(state.get("last_count") or 0),
    }


def _telegram_site_link() -> str:
    base = (PUBLIC_BASE_URL or "https://flipscope-vaakuum.msk1.amvera.tech").rstrip("/")
    return f"{base}/?utm_source=telegram&utm_medium=channel&utm_campaign=hot_lot"


def _city_priority(city: object) -> int:
    """Москва — 3, крупные города — 2, остальные — 1."""
    norm = _norm_city(city)
    if not norm:
        return 0
    if norm == "москва":
        return 3
    if norm in TG_DIGEST_BIG_CITIES:
        return 2
    return 1


def _format_hot_post(deal) -> str:
    """Тизер одного горячего лота для канала: с ценой и фото, но без дохода и ссылки на Авито."""
    listing = deal.listing
    name = deal.config.label if deal.config else listing.title
    lines = ["🔥 Горячий лот FlipScope", "", name]
    if listing.city:
        lines.append(f"📍 {listing.city}")
    condition = _condition_text(deal)
    if condition:
        lines.append(f"♻️ Состояние: {condition[:32]}")
    lines += [
        f"💸 Цена: {_fmt_money(listing.price)}",
        "",
        "Лот заметно дешевле рынка. Сколько на нём можно заработать, какие риски и стоит ли ехать — смотри на сайте.",
        "",
        "Все горячие лоты, фильтры по городу и модели и оценка дохода — на FlipScope. Оформи подписку и забирай лучшие предложения первым.",
    ]
    return "\n".join(lines)[:1020]


def _download_image(url: str, limit: int = 5 * 1024 * 1024) -> bytes:
    """Скачиваем фото лота, чтобы отдать его в Telegram файлом (надёжнее, чем ссылкой)."""
    if not _safe_avito_image(url):
        return b""
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; FlipScopeBot/1.0)"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        data = response.read(limit + 1)
    if not data or len(data) > limit:
        return b""
    return data


def _image_kind(data: bytes) -> tuple[str, str]:
    if data.startswith(b"\xff\xd8"):
        return "photo.jpg", "image/jpeg"
    if data.startswith(b"\x89PNG"):
        return "photo.png", "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "photo.webp", "image/webp"
    return "photo.jpg", "image/jpeg"


def _telegram_send_photo(photo: str, caption: str, button_text: str, button_url: str) -> tuple[bool, str]:
    """Пост с фото и кнопкой-ссылкой на сайт: сначала загружаем картинку файлом, затем пробуем ссылкой."""
    token, channel = _telegram_config()
    if not token or not channel:
        return False, "not_configured"
    caption_text = caption[:1024]
    markup = {"inline_keyboard": [[{"text": button_text, "url": button_url}]]}
    try:
        data_bytes = _download_image(photo)
    except Exception:  # noqa: BLE001
        data_bytes = b""
    last_error = ""
    if data_bytes:
        filename, mime = _image_kind(data_bytes)
        boundary = "----FlipScopeBoundary" + uuid.uuid4().hex
        parts: list[bytes] = []
        for key, value in (
            ("chat_id", str(channel)),
            ("caption", caption_text),
            ("reply_markup", json.dumps(markup, ensure_ascii=False)),
        ):
            parts.append(
                (
                    f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n"
                ).encode("utf-8")
                + value.encode("utf-8")
                + b"\r\n"
            )
        parts.append(
            (
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"{filename}\"\r\n"
                f"Content-Type: {mime}\r\n\r\n"
            ).encode("utf-8")
            + data_bytes
            + b"\r\n"
        )
        parts.append(f"--{boundary}--\r\n".encode("utf-8"))
        request = urllib.request.Request(
            f"{TELEGRAM_API_BASE}/bot{token}/sendPhoto",
            data=b"".join(parts),
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                data = json.loads(response.read().decode("utf-8"))
            if data.get("ok"):
                return True, "ok"
            last_error = str(data.get("description") or "telegram error")[:200]
        except urllib.error.HTTPError as exc:
            try:
                body = json.loads(exc.read().decode("utf-8", "replace"))
                last_error = str(body.get("description") or exc)[:200]
            except Exception:  # noqa: BLE001
                last_error = str(exc)[:200]
        except (urllib.error.URLError, OSError, ValueError) as exc:
            last_error = str(exc)[:200]
    # Запасной вариант — Telegram сам скачает картинку по ссылке.
    payload: dict = {
        "chat_id": channel,
        "photo": photo,
        "caption": caption_text,
        "reply_markup": markup,
    }
    try:
        data = _telegram_call(token, "sendPhoto", payload, timeout=12)
        if data.get("ok"):
            return True, "ok"
        last_error = str(data.get("description") or last_error or "telegram error")[:200]
    except (urllib.error.URLError, OSError, ValueError) as exc:
        last_error = last_error or str(exc)[:200]
    return False, last_error or "photo error"


def _maybe_send_hot_digest(force: bool = False) -> dict:
    """Автоподборка: раз в N минут публикует в канале новые HOT-лоты — каждый отдельным постом с фото.

    Сначала уходят лоты из Москвы и крупных городов. В посте только модель, город, цена,
    фото и кнопка на сайт (доход, рынок и ссылка на Авито — уже на сайте по подписке).
    Повторно тот же лот не шлём, пока его цена не снизилась. Если новых лотов нет —
    молчим, чтобы канал не засорять.
    """
    settings = _load_settings()
    token, channel = _telegram_config()
    if not token or not channel:
        return {"sent": 0, "status": "not_configured", "message": "Сначала сохрани токен бота и канал."}
    if not force and not settings.get("tg_digest_enabled", True):
        return {"sent": 0, "status": "disabled"}
    interval = int(settings.get("tg_digest_minutes") or 120) * 60
    limit = int(settings.get("tg_digest_limit") or 3)
    with _TG_DIGEST_LOCK:
        state = _load_json_file(TG_DIGEST_STATE_FILE, {})
        if not isinstance(state, dict):
            state = {}
        now_ts = time.time()
        last_check = float(state.get("last_check_ts") or 0)
        if not force and last_check and now_ts - last_check < interval:
            return {
                "sent": 0,
                "status": "wait",
                "next_in": max(0, int(interval - (now_ts - last_check))),
                "last_sent_at": str(state.get("last_sent_at") or ""),
            }
        deals = _live_deals()
        now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if not deals:
            state.update({"last_check_ts": now_ts, "last_check_at": now_iso})
            _save_json_file(TG_DIGEST_STATE_FILE, state)
            return {"sent": 0, "status": "empty", "message": "Живая база пуста."}
        sent_map = state.get("sent") if isinstance(state.get("sent"), dict) else {}
        picked = []
        for deal in deals:
            if deal.tier != "HOT" or not _quality_deal(deal):
                continue
            if deal.profit is None or float(deal.profit) <= 0:
                continue
            # В канал — только б/у в хорошем или отличном состоянии, без новых запечатанных.
            if _condition_rank(deal) < 3:
                continue
            if not _safe_avito_url(deal.listing.url):
                continue
            # В канал берём только лоты с фото — каждый пост должен быть с картинкой.
            if not _listing_photos(deal.listing.extra):
                continue
            lid = str(deal.listing.id)
            previous = sent_map.get(lid) if isinstance(sent_map.get(lid), dict) else None
            if previous and float(previous.get("price") or 0) <= float(deal.listing.price or 0):
                continue
            picked.append(deal)
        # Москва и крупные города — в приоритете, внутри группы — самые доходные лоты.
        picked.sort(
            key=lambda d: (
                -_city_priority(d.listing.city),
                -_resale_score(d),
                -float(d.score or 0),
            )
        )
        picked = picked[:limit]
        if not picked:
            state.update({"last_check_ts": now_ts, "last_check_at": now_iso})
            _save_json_file(TG_DIGEST_STATE_FILE, state)
            return {"sent": 0, "status": "empty", "message": "Новых горячих лотов нет — все уже отправлены."}
        link = _telegram_site_link()
        titles: list[str] = []
        errors: list[str] = []
        photo_errors: list[str] = []
        photos_sent = 0
        for deal in picked:
            name = str(deal.config.label if deal.config else deal.listing.title)
            photo = next(iter(_listing_photos(deal.listing.extra)), "")
            caption = _format_hot_post(deal)
            ok, status = (False, "no_photo")
            if photo:
                ok, status = _telegram_send_photo(photo, caption, "Смотреть на FlipScope", link)
                if ok:
                    photos_sent += 1
                else:
                    photo_errors.append(f"{name}: {status}")
            if not ok:
                # Если фото не приняли — публикуем тот же тизер текстом с кнопкой на сайт.
                ok, status = _send_telegram(caption, link, disable_preview=True, button_text="Смотреть на FlipScope")
            if not ok:
                errors.append(f"{name}: {status}")
                continue
            lid = str(deal.listing.id)
            sent_map[lid] = {"price": int(deal.listing.price or 0), "sent_at": now_iso}
            titles.append(name)
            if len(titles) < len(picked):
                time.sleep(1.5)
        if not titles:
            first_error = errors[0] if errors else "telegram error"
            return {
                "sent": 0,
                "status": "error",
                "error": first_error,
                "message": f"Telegram не принял лоты: {first_error}",
            }
        if len(sent_map) > 3000:
            ordered = sorted(sent_map.items(), key=lambda kv: str((kv[1] or {}).get("sent_at") or ""))
            sent_map = dict(ordered[-3000:])
        state.update(
            {
                "sent": sent_map,
                "last_check_ts": time.time(),
                "last_check_at": now_iso,
                "last_sent_at": now_iso,
                "last_count": len(titles),
                "last_titles": titles,
                "last_errors": errors[:5],
                "last_photo_errors": photo_errors[:5],
            }
        )
        _save_json_file(TG_DIGEST_STATE_FILE, state)
        return {
            "sent": len(titles),
            "status": "ok",
            "sent_at": now_iso,
            "titles": titles,
            "photos": photos_sent,
            "photo_errors": photo_errors,
            "failed": errors,
        }


def _telegram_digest_loop() -> None:
    """Фоновая автоподборка горячих лотов в Telegram-канал."""
    time.sleep(40)
    while True:
        try:
            result = _maybe_send_hot_digest(False)
            if result.get("status") == "ok":
                print("telegram digest sent:", result.get("sent"), flush=True)
            elif result.get("status") == "error":
                print("telegram digest error:", str(result.get("error"))[:160], flush=True)
        except Exception as exc:  # noqa: BLE001
            print("telegram digest loop:", str(exc)[:200], flush=True)
        time.sleep(60)


def _notify_watchlist(deals: list, candidate_ids: set[str], now: str) -> int:
    """Личные уведомления в Telegram по наблюдениям («сообщи, если дешевле N»)."""
    if not candidate_ids:
        return 0
    token, _channel = _telegram_config()
    if not token:
        return 0
    with TG_LOCK:
        store = _load_tg_store()
        chat_map = {
            str(acc_id): info.get("chat_id")
            for acc_id, info in (store.get("accounts") or {}).items()
            if isinstance(info, dict) and info.get("chat_id") not in (None, "")
        }
    if not chat_map:
        return 0
    sent_count = 0
    for account_id, items in WATCH_STORE.all().items():
        chat_id = chat_map.get(account_id)
        if not chat_id:
            continue
        changed = False
        updated_items: list[dict] = []
        for raw_item in items:
            item = dict(raw_item)
            tokens = _normalize_query(str(item.get("query") or ""))
            if not tokens:
                updated_items.append(item)
                continue
            max_price = float(item.get("max_price") or 0)
            city_norm = _norm_city(item.get("city")) if item.get("city") else ""
            notified = set(str(x) for x in (item.get("notified_ids") or []))
            matches = [
                d for d in deals
                if str(d.listing.id) in candidate_ids
                and str(d.listing.id) not in notified
                and _watch_matches(d, tokens, max_price, city_norm)
            ]
            matches.sort(key=lambda d: (-(float(d.profit or 0)), float(d.listing.price or 0)))
            for deal in matches[:3]:
                ok, _status = _send_telegram(_format_watch_alert(deal, item), _safe_avito_url(deal.listing.url), chat_id=chat_id)
                notified.add(str(deal.listing.id))
                changed = True
                if ok:
                    sent_count += 1
            if len(notified) > 400:
                notified = set(sorted(notified)[-400:])
            item["notified_ids"] = sorted(notified)
            updated_items.append(item)
        if changed:
            WATCH_STORE.replace(account_id, updated_items)
    return sent_count


def _handle_bot_update(accounts: dict, codes: dict, update: dict, token: str) -> None:
    msg = update.get("message") if isinstance(update, dict) else None
    if not isinstance(msg, dict):
        return
    text = str(msg.get("text") or "").strip()
    chat = msg.get("chat") or {}
    chat_id = chat.get("id") if isinstance(chat, dict) else None
    if not chat_id or not text.startswith("/"):
        return
    cmd, _, arg = text.partition(" ")
    cmd = cmd.split("@")[0].lower()
    code = arg.strip().upper()
    if cmd == "/start" and code:
        entry = codes.get(code)
        if isinstance(entry, dict) and float(entry.get("expires_at") or 0) > time.time():
            account_id = str(entry.get("account_id") or "")
            accounts[account_id] = {
                "chat_id": chat_id,
                "username": str(chat.get("username") or ""),
                "linked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
            codes.pop(code, None)
            _send_telegram("Telegram подключён к FlipScope. Сюда будут приходить совпадения по твоему наблюдению за ценами. Отключить: /stop", "", chat_id=chat_id)
        else:
            _send_telegram("Ссылка для подключения устарела. Открой раздел «Наблюдение» на сайте и получи новую.", "", chat_id=chat_id)
    elif cmd == "/stop":
        for acc_id, info in list(accounts.items()):
            if isinstance(info, dict) and str(info.get("chat_id")) == str(chat_id):
                accounts.pop(acc_id, None)
        _send_telegram("Уведомления FlipScope отключены.", "", chat_id=chat_id)
    else:
        _send_telegram("Привет! Это бот FlipScope. Чтобы получать совпадения по наблюдению, открой раздел «Наблюдение» на сайте и нажми «Подключить Telegram».", "", chat_id=chat_id)


def _telegram_bot_loop() -> None:
    """Фоновый приём сообщений бота (/start <код> привязывает Telegram к аккаунту)."""
    while True:
        token, _channel = _telegram_config()
        if not token:
            time.sleep(20)
            continue
        try:
            with TG_LOCK:
                offset = int(((_load_tg_store().get("bot") or {}).get("offset")) or 0)
            try:
                data = _telegram_call(token, "getUpdates", {"offset": offset, "timeout": 20, "allowed_updates": ["message"]}, timeout=30)
            except (urllib.error.URLError, OSError, ValueError):
                time.sleep(10)
                continue
            updates = data.get("result") if isinstance(data, dict) and data.get("ok") else []
            if updates:
                with TG_LOCK:
                    store = _load_tg_store()
                    accounts = store.setdefault("accounts", {})
                    codes = store.setdefault("codes", {})
                    for update in updates:
                        try:
                            upd_id = int(update.get("update_id") or 0)
                            if upd_id >= offset:
                                offset = upd_id + 1
                            _handle_bot_update(accounts, codes, update, token)
                        except Exception as exc:  # noqa: BLE001
                            print("tg update failed:", str(exc)[:160])
                    now_ts = time.time()
                    for stale in [k for k, v in codes.items() if not isinstance(v, dict) or float(v.get("expires_at") or 0) <= now_ts]:
                        codes.pop(stale, None)
                    store.setdefault("bot", {})["offset"] = offset
                    _save_json_file(TG_LINKS_FILE, store)
        except Exception as exc:  # noqa: BLE001
            print("telegram bot loop:", str(exc)[:160])
            time.sleep(10)


class AppHandler(BaseHTTPRequestHandler):
    server_version = "FlipScope/0.2"

    def log_message(self, fmt: str, *args: object) -> None:
        print(f"[{self.log_date_time_string()}] {fmt % args}")

    # --- helpers -------------------------------------------------------------
    def _cookie_client(self) -> tuple[str, bool]:
        raw = self.headers.get("Cookie", "")
        jar = SimpleCookie()
        try:
            jar.load(raw)
        except Exception:
            jar = SimpleCookie()
        morsel = jar.get(COOKIE_NAME)
        if morsel is not None and re.fullmatch(r"[a-f0-9]{32}", morsel.value or ""):
            return morsel.value, False
        return uuid.uuid4().hex, True

    def _session_token(self) -> str:
        header_token = (self.headers.get("X-FS-Session") or "").strip()
        if re.fullmatch(r"[A-Za-z0-9_-]{20,128}", header_token):
            return header_token
        jar = SimpleCookie()
        try:
            jar.load(self.headers.get("Cookie", ""))
        except Exception:
            return ""
        morsel = jar.get(SESSION_COOKIE)
        value = (morsel.value or "").strip() if morsel is not None else ""
        if re.fullmatch(r"[A-Za-z0-9_-]{20,128}", value):
            return value
        return ""

    def _session_cookie(self, token: str, max_age: int = SESSION_MAX_AGE) -> str:
        secure = "; Secure" if PUBLIC_BASE_URL.lower().startswith("https://") else ""
        return f"{SESSION_COOKIE}={token}; Path=/; Max-Age={max_age}; HttpOnly; SameSite=Lax{secure}"

    def _clear_session_cookie(self) -> str:
        secure = "; Secure" if PUBLIC_BASE_URL.lower().startswith("https://") else ""
        return f"{SESSION_COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax{secure}"

    def _account_context(self) -> tuple[str | None, str]:
        token = self._session_token()
        if not token:
            return None, ""
        return ACCOUNTS.resolve(token), token

    def _usage_for(self, client_id: str, account_id: str | None = None) -> dict:
        return _apply_account(USAGE.snapshot(client_id), ACCOUNTS.snapshot(account_id) if account_id else None)

    def _cors_origin(self) -> str | None:
        origin = self.headers.get("Origin") or ""
        if not origin:
            return None
        try:
            host = (urlparse(origin).hostname or "").lower()
        except ValueError:
            return None
        if host == "avito.ru" or host.endswith(".avito.ru"):
            return origin
        if host in ("127.0.0.1", "localhost"):
            return origin
        return None

    def _cors_allowed(self) -> bool:
        origin = self.headers.get("Origin")
        return not origin or bool(self._cors_origin())

    def _admin_token(self) -> str | None:
        jar = SimpleCookie()
        try:
            jar.load(self.headers.get("Cookie", ""))
        except Exception:
            return None
        morsel = jar.get(ADMIN_COOKIE)
        if morsel is None or not morsel.value:
            return None
        with ADMIN_LOCK:
            expires = ADMIN_TOKENS.get(morsel.value)
            if expires and expires > time.time():
                return morsel.value
            ADMIN_TOKENS.pop(morsel.value, None)
        return None

    def _is_admin(self) -> bool:
        return self._admin_token() is not None

    def _admin_cookie(self, token: str, max_age: int = ADMIN_TOKEN_TTL) -> str:
        secure = "; Secure" if PUBLIC_BASE_URL.lower().startswith("https://") else ""
        return f"{ADMIN_COOKIE}={token}; Path=/; Max-Age={max_age}; HttpOnly; SameSite=Lax{secure}"

    def _send_json(
        self,
        value: object,
        status: int = 200,
        set_client: str | None = None,
        cors: bool = False,
        cookies: list[str] | None = None,
    ) -> None:
        payload = json.dumps(value, ensure_ascii=False).encode("utf-8")
        use_gzip = len(payload) >= 1024 and "gzip" in self.headers.get("Accept-Encoding", "").lower()
        if use_gzip:
            payload = gzip.compress(payload, compresslevel=6)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self._send_security_headers()
        self.send_header("Cache-Control", "no-store")
        if use_gzip:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        if cors:
            origin = self._cors_origin()
            if origin:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
                self.send_header("Access-Control-Allow-Private-Network", "true")
        if set_client:
            secure = "; Secure" if PUBLIC_BASE_URL.lower().startswith("https://") else ""
            self.send_header(
                "Set-Cookie",
                f"{COOKIE_NAME}={set_client}; Path=/; Max-Age={COOKIE_MAX_AGE}; SameSite=Lax; HttpOnly{secure}",
            )
        for cookie in cookies or []:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(payload)

    def _send_security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
        self.send_header("Content-Security-Policy", CSP_HEADER)
        if PUBLIC_BASE_URL.lower().startswith("https://"):
            self.send_header("Strict-Transport-Security", "max-age=31536000; includeSubDomains")

    def _read_json(self) -> tuple[dict | None, str | None]:
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None, "Некорректный Content-Length"
        if size <= 0:
            return None, "Пустой запрос"
        if size > MAX_BODY:
            return None, "Слишком большой запрос (максимум 2 МБ)"
        try:
            payload = json.loads(self.rfile.read(size).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None, "Некорректный JSON"
        if not isinstance(payload, dict):
            return None, "Ожидался JSON-объект"
        return payload, None

    # --- OPTIONS (CORS для сбора из Chrome на avito.ru) ----------------------
    def do_OPTIONS(self) -> None:  # noqa: N802
        if urlparse(self.path).path != "/api/ingest-avito":
            self._send_json({"error": "Not found"}, 404)
            return
        if not self._cors_allowed():
            self._send_json({"error": "Origin not allowed"}, 403)
            return
        origin = self._cors_origin()
        self.send_response(204)
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Max-Age", "600")
        self.end_headers()

    # --- GET ------------------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802
        path = unquote(urlparse(self.path).path)

        if path == "/api/health":
            self._send_json({"ok": True, "service": "FlipScope", "free_limit": FREE_LIMIT})
            return

        if path == "/api/usage":
            client_id, is_new = self._cookie_client()
            account_id, _ = self._account_context()
            summary = _live_summary()
            alerts = _load_json_file(ALERTS_FILE, [])
            try:
                demo_count = len(_load_sample_rows())
            except (OSError, json.JSONDecodeError, KeyError, TypeError):
                demo_count = 35
            self._send_json(
                {
                    "usage": self._usage_for(client_id, account_id),
                    "promo_enabled": True,
                    "source": "demo/manual/avito",
                    "sources": {
                        "demo": demo_count,
                        "avito": summary["count"],
                    },
                    "avito_meta": summary["meta"],
                    "alerts_count": len(alerts) if isinstance(alerts, list) else 0,
                    "telegram_configured": _telegram_configured(),
                },
                set_client=client_id if is_new else None,
            )
            return

        if path == "/api/sample":
            try:
                self._send_json(json.loads(SAMPLE_FILE.read_text(encoding="utf-8")))
            except (OSError, json.JSONDecodeError) as exc:
                self._send_json({"error": f"Не удалось загрузить демо-данные: {exc}"}, 500)
            return

        if path == "/api/alerts":
            alerts = _load_json_file(ALERTS_FILE, [])
            self._send_json(
                {
                    "alerts": alerts[:50] if isinstance(alerts, list) else [],
                    "alert_tiers": sorted(ALERT_TIERS),
                    "telegram_configured": _telegram_configured(),
                }
            )
            return

        if path == "/api/config":
            self._send_json(_public_config())
            return

        if path == "/api/cities":
            self._send_json(_cities_payload())
            return

        if path == "/api/catalog":
            self._send_json(_build_catalog(parse_qs(urlparse(self.path).query)))
            return

        if path == "/api/journal":
            self._handle_journal_get()
            return

        if path == "/api/watchlist":
            self._handle_watchlist_get()
            return

        if path == "/api/opportunities":
            self._handle_opportunities(parse_qs(urlparse(self.path).query))
            return

        if path == "/api/admin/overview":
            if not self._is_admin():
                self._send_json({"error": "Требуется вход владельца"}, 401)
                return
            codes = _load_codes()
            items = []
            for code, entry in codes.items():
                if not isinstance(entry, dict):
                    continue
                items.append(
                    {
                        "code": code,
                        "days": entry.get("days"),
                        "price": entry.get("price"),
                        "buyer": entry.get("buyer", ""),
                        "note": entry.get("note", ""),
                        "created_at": entry.get("created_at"),
                        "expires_at": entry.get("expires_at"),
                        "used_at": entry.get("used_at"),
                        "login": entry.get("used_login") or "",
                        "bound": bool(entry.get("used_by_account")),
                        "revoke_reason": entry.get("revoke_reason") or "",
                        "status": _code_status(entry),
                    }
                )
            items.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
            stats = USAGE.stats()
            account_stats = ACCOUNTS.stats()
            stats["active_subscriptions"] = int(stats.get("active_subscriptions", 0)) + int(account_stats.get("active_subscriptions", 0))
            stats["accounts"] = account_stats.get("accounts", 0)
            stats["codes_active"] = sum(1 for item in items if item["status"] == "active")
            stats["codes_used"] = sum(1 for item in items if item["status"] == "used")
            live_doc = _load_live_doc()
            live_meta = live_doc.get("meta") if isinstance(live_doc.get("meta"), dict) else {}
            status_doc = _update_status()
            if not status_doc:
                saved_status = _load_json_file(SNAPSHOT_STATUS_FILE, {})
                status_doc = saved_status if isinstance(saved_status, dict) else {}
            self._send_json(
                {
                    "settings": _admin_settings_view(),
                    "codes": items[:200],
                    "stats": stats,
                    "admin_configured": True,
                    "snapshot": {
                        "count": len(live_doc.get("listings") or []),
                        "collected_at": live_meta.get("collected_at") or "",
                        "source": live_meta.get("source") or "",
                        "queries": len(live_meta.get("queries") or []),
                        "deals_cache": DEALS_CACHE_FILE.is_file(),
                        "catalog_cache": CATALOG_CACHE_FILE.is_file(),
                        "update": status_doc,
                    },
                    "digest": _tg_digest_status(),
                    "journal_total": sum(len(v) for v in JOURNAL_STORE.all().values()),
                    "watch_total": sum(len(v) for v in WATCH_STORE.all().values()),
                }
            )
            return

        # Статика. Всё, что не /api, отдаём из web/.
        if path.startswith("/api/"):
            self._send_json({"error": "Not found"}, 404)
            return

        if path in ("/admin", "/admin/"):
            relative = "admin.html"
        else:
            relative = "index.html" if path in ("", "/") else path.lstrip("/")
        target = (WEB_ROOT / relative).resolve()
        try:
            target.relative_to(WEB_ROOT.resolve())
        except ValueError:
            self._send_json({"error": "Not found"}, 404)
            return
        if not target.is_file():
            self._send_json({"error": "Not found"}, 404)
            return

        if target.suffix == ".webmanifest":
            content_type = "application/manifest+json"
        else:
            content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in (
            "application/javascript",
            "application/json",
            "image/svg+xml",
            "application/manifest+json",
        ):
            content_type += "; charset=utf-8"
        payload = target.read_bytes()
        etag = '"' + hashlib.md5(payload).hexdigest()[:16] + '"'
        cache_control = "public, max-age=86400" if relative.startswith("assets/") else "no-cache"
        if self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self._send_security_headers()
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", cache_control)
            self.end_headers()
            return
        compressible = content_type.startswith(("text/", "image/svg+xml", "application/javascript", "application/json", "application/manifest+json"))
        use_gzip = compressible and len(payload) >= 1024 and "gzip" in self.headers.get("Accept-Encoding", "").lower()
        if use_gzip:
            payload = gzip.compress(payload, compresslevel=6)
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self._send_security_headers()
        self.send_header("ETag", etag)
        self.send_header("Cache-Control", cache_control)
        if use_gzip:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        self.end_headers()
        self.wfile.write(payload)

    # --- POST -----------------------------------------------------------------
    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path

        if path == "/api/activate":
            self._handle_activate()
            return
        if path == "/api/login":
            self._handle_login()
            return
        if path == "/api/logout":
            self._handle_logout()
            return
        if path == "/api/admin/login":
            self._handle_admin_login()
            return
        if path == "/api/admin/logout":
            self._handle_admin_logout()
            return
        if path == "/api/admin/codes":
            self._handle_admin_create_code()
            return
        if path == "/api/admin/codes/revoke":
            self._handle_admin_revoke_code()
            return
        if path == "/api/admin/settings":
            self._handle_admin_settings()
            return
        if path == "/api/admin/telegram/test":
            self._handle_admin_telegram_test()
            return
        if path == "/api/admin/telegram/digest":
            self._handle_admin_telegram_digest()
            return
        if path == "/api/admin/snapshot":
            self._handle_admin_snapshot()
            return
        if path == "/api/admin/ingest":
            self._handle_ingest(admin=True)
            return
        if path == "/api/journal/save":
            self._handle_journal_save()
            return
        if path == "/api/journal/delete":
            self._handle_journal_delete()
            return
        if path == "/api/watchlist/save":
            self._handle_watchlist_save()
            return
        if path == "/api/watchlist/delete":
            self._handle_watchlist_delete()
            return
        if path == "/api/watchlist/telegram-link":
            self._handle_telegram_link()
            return
        if path == "/api/ingest-avito":
            self._handle_ingest()
            return
        if path == "/api/exchange":
            self._handle_exchange()
            return
        if path == "/api/compare":
            self._handle_compare()
            return
        if path != "/api/search":
            self._send_json({"error": "Not found"}, 404)
            return

        ip = self.client_address[0] if self.client_address else "?"
        if not _rate_ok(f"search:{ip}", 60, 60):
            self._send_json({"error": "Слишком много запросов. Подожди минуту."}, 429)
            return
        client_id, is_new = self._cookie_client()
        set_cookie = client_id if is_new else None
        account_id, _ = self._account_context()
        account_snapshot = ACCOUNTS.snapshot(account_id) if account_id else None
        account_active = bool(account_snapshot and account_snapshot.get("subscribed"))
        usage = self._usage_for(client_id, account_id)
        if not usage["subscribed"] and usage["remaining"] <= 0:
            revoked = bool(usage.get("revoked"))
            reason = str(usage.get("revoked_reason") or "").strip()
            message = (
                f"Подписка отозвана владельцем{': ' + reason if reason else ''}. Доступ остановлен — напиши владельцу, если это ошибка."
                if revoked
                else "Бесплатные поиски закончились. Оформи подписку, чтобы продолжить."
            )
            self._send_json(
                {
                    "error": "subscription_revoked" if revoked else "free_limit_reached",
                    "message": message,
                    "usage": usage,
                },
                status=402,
                set_client=set_cookie,
            )
            return

        payload, error = self._read_json()
        if error or payload is None:
            self._send_json({"error": error or "Некорректный запрос"}, 400, set_client=set_cookie)
            return

        source = payload.get("source") if payload.get("source") in ("demo", "own", "avito") else "demo"
        try:
            if source == "own":
                rows = payload.get("listings")
                if not isinstance(rows, list) or not rows:
                    self._send_json(
                        {"error": "Своя выборка пуста. Добавь объявления или переключись на демо-базу."},
                        400,
                        set_client=set_cookie,
                    )
                    return
                if len(rows) > 2000:
                    self._send_json({"error": "Можно анализировать до 2000 объявлений"}, 413, set_client=set_cookie)
                    return
            elif source == "avito":
                rows = _load_live_rows()
                if not rows:
                    self._send_json(
                        {"error": "Живая выборка Авито пока пуста. Соберите объявления из Chrome."},
                        400,
                        set_client=set_cookie,
                    )
                    return
            else:
                rows = _load_sample_rows()

            settings = _parse_settings(payload.get("settings"))
            if source == "avito" and settings == Settings():
                deals = _live_deals()
            else:
                listings = [Listing.from_dict(row) for row in rows]
                deals = analyze_listings(listings, settings)
        except (KeyError, TypeError, ValueError) as exc:
            self._send_json(
                {"error": f"Проверь формат объявлений: {exc}"},
                400,
                set_client=set_cookie,
            )
            return

        query = str(payload.get("query") or "").strip()[:120]
        city_raw = str(payload.get("city") or "").strip()[:80]
        city_norm = _norm_city(city_raw) if city_raw else ""
        tokens = _normalize_query(query)
        matched = [
            deal
            for deal in deals
            if _deal_matches(deal, tokens)
            and not deal.flags.is_accessory
            and not deal.flags.exchange_only
            and not deal.flags.is_sold
            and not deal.flags.price_bait
            and not deal.flags.is_locked
            and not deal.flags.is_rental
            and not deal.flags.is_fake
            and not deal.flags.is_parts
            # В живой базе неопознанные объявления — это в основном зарядки, чехлы и запчасти:
            # в результатах поиска по модели им не место.
            and not (source == "avito" and deal.config is None)
            and not (deal.config is None and int(deal.listing.price or 0) < 3000)
        ]
        if city_norm:
            matched = [deal for deal in matched if _norm_city(deal.listing.city) == city_norm]

        # Поиск без единого совпадения не списывает бесплатный лимит.
        if matched:
            if account_active:
                allowed, updated = True, self._usage_for(client_id, account_id)
            else:
                allowed, updated = USAGE.record_search(client_id)
                updated = _apply_account(updated, account_snapshot)
            if not allowed:
                self._send_json(
                    {"error": "free_limit_reached", "usage": updated},
                    status=402,
                    set_client=set_cookie,
                )
                return
        else:
            updated = self._usage_for(client_id, account_id)

        visible = [deal for deal in matched if deal.tier != "SKIP"]
        tier_counts: dict[str, int] = {}
        for deal in matched:
            tier_counts[deal.tier] = tier_counts.get(deal.tier, 0) + 1
        self._send_json(
            {
                "query": query,
                "source": source,
                "city": city_raw,
                "matched": len(matched),
                "visible": len(visible),
                "deals": [_deal_payload(deal) for deal in matched],
                "tier_counts": tier_counts,
                "usage": updated,
                "settings": {
                    "min_roi": settings.min_roi,
                    "min_profit": settings.min_profit,
                    "min_samples": settings.min_samples,
                },
            },
            set_client=set_cookie,
        )

    # --- Инструменты по подписке: сравнение вариантов и топ возможностей ------
    def _subscription_gate(self, usage: dict) -> dict | None:
        if usage.get("subscribed"):
            return None
        revoked = bool(usage.get("revoked"))
        reason = str(usage.get("revoked_reason") or "").strip()
        if revoked:
            message = (
                f"Подписка отозвана владельцем{': ' + reason if reason else ''}. "
                "Инструмент доступен по подписке — напиши владельцу, если это ошибка."
            )
            error = "subscription_revoked"
        else:
            message = (
                "Инструмент доступен по подписке FlipScope: сравнение вариантов, топ возможностей "
                "и чек-лист осмотра. Оформи доступ у владельца."
            )
            error = "subscription_required"
        return {"error": error, "message": message, "usage": usage}

    def _handle_opportunities(self, params: dict) -> None:
        """Топ лотов по доходу из всей базы — только для подписчиков."""
        ip = self.client_address[0] if self.client_address else "?"
        if not _rate_ok(f"opps:{ip}", 80, 60):
            self._send_json({"error": "Слишком много запросов. Подожди минуту."}, 429)
            return
        client_id, is_new = self._cookie_client()
        set_client = client_id if is_new else None
        account_id, _ = self._account_context()
        usage = self._usage_for(client_id, account_id)
        gate = self._subscription_gate(usage)
        if gate:
            self._send_json(gate, 403, set_client=set_client)
            return
        city_raw = str((params.get("city") or [""])[0] or "").strip()[:80]
        city_norm = _norm_city(city_raw) if city_raw else ""
        try:
            limit = max(1, min(24, int((params.get("limit") or ["9"])[0])))
        except (TypeError, ValueError):
            limit = 9
        try:
            max_price = int(float((params.get("max_price") or ["0"])[0] or 0))
        except (TypeError, ValueError):
            max_price = 0
        deals = _live_deals()
        if not deals:
            self._send_json({"error": "Живая база Авито пока пуста."}, 503, set_client=set_client)
            return
        candidates = []
        for deal in deals:
            if deal.tier == "SKIP" or not _quality_deal(deal):
                continue
            if deal.profit is None or float(deal.profit) <= 0:
                continue
            price = int(deal.listing.price or 0)
            if max_price and price > max_price:
                continue
            if city_norm and _norm_city(deal.listing.city) != city_norm:
                continue
            candidates.append(deal)
        tier_rank = {"HOT": 0, "CHECK": 1, "WATCH": 2, "RISK": 3}
        candidates.sort(
            key=lambda d: (tier_rank.get(d.tier, 4), -_resale_score(d), -float(d.score or 0))
        )
        items = [_short_deal(d) for d in candidates[:limit]]
        self._send_json(
            {
                "ok": True,
                "city": city_raw,
                "max_price": max_price,
                "total": len(candidates),
                "items": items,
                "usage": usage,
            },
            set_client=set_client,
        )

    def _handle_compare(self) -> None:
        """Сравнение вариантов одного телефона — только для подписчиков."""
        ip = self.client_address[0] if self.client_address else "?"
        if not _rate_ok(f"compare:{ip}", 40, 60):
            self._send_json({"error": "Слишком много запросов. Подожди минуту."}, 429)
            return
        client_id, is_new = self._cookie_client()
        set_client = client_id if is_new else None
        payload, error = self._read_json()
        if error or payload is None:
            self._send_json({"error": error or "Некорректный запрос"}, 400, set_client=set_client)
            return
        account_id, _ = self._account_context()
        usage = self._usage_for(client_id, account_id)
        gate = self._subscription_gate(usage)
        if gate:
            self._send_json(gate, 403, set_client=set_client)
            return
        query = str(payload.get("query") or "").strip()[:120]
        if not query:
            self._send_json({"error": "Укажи модель телефона для сравнения."}, 400, set_client=set_client)
            return
        tokens = _normalize_query(query)
        city_raw = str(payload.get("city") or "").strip()[:80]
        city_norm = _norm_city(city_raw) if city_raw else ""
        deals = _live_deals()
        if not deals:
            self._send_json({"error": "Живая база Авито пока пуста."}, 503, set_client=set_client)
            return
        matched = [deal for deal in deals if _deal_matches(deal, tokens) and _quality_deal(deal)]
        if city_norm:
            matched = [deal for deal in matched if _norm_city(deal.listing.city) == city_norm]
        matched.sort(key=lambda deal: (int(deal.listing.price or 0), -float(deal.score or 0)))
        items = [_short_deal(deal) for deal in matched[:14]]
        self._send_json(
            {
                "ok": True,
                "query": query,
                "city": city_raw,
                "total": len(matched),
                "items": items,
                "usage": usage,
            },
            set_client=set_client,
        )

    def _handle_exchange(self) -> None:
        payload, error = self._read_json()
        if error or payload is None:
            self._send_json({"error": error or "Некорректный запрос"}, 400)
            return
        my_title = str(payload.get("my_title") or "").strip()[:120]
        wanted = str(payload.get("wanted") or "").strip()[:120]
        city_raw = str(payload.get("city") or "").strip()[:80]
        condition_key = str(payload.get("condition") or "good").strip().lower()
        if not my_title or not wanted or not city_raw:
            self._send_json({"error": "Заполни свой телефон, желаемый телефон и город."}, 400)
            return
        coef, condition_label = CONDITION_COEF.get(condition_key, (1.0, "Хорошее"))
        wanted_tokens = _match_tokens(wanted)
        if not wanted_tokens:
            self._send_json({"error": "Укажи модель телефона, который хочешь получить."}, 400)
            return
        try:
            deals = _live_deals()
        except Exception as exc:
            self._send_json({"error": f"Не удалось проанализировать базу: {exc}"}, 500)
            return
        if not deals:
            self._send_json({"error": "Живая база Авито пока пуста."}, 503)
            return

        # Оценка телефона пользователя по медиане его конфигурации в живой базе.
        my_config = parse_phone(my_title, "")
        my_market = None
        my_value = None
        my_config_label = None
        if my_config is not None:
            market_values = [
                float(deal.market_base)
                for deal in deals
                if deal.config is not None
                and deal.config.key == my_config.key
                and deal.market_base
            ]
            if market_values:
                market_values.sort()
                my_market = market_values[len(market_values) // 2]
                my_value = my_market * coef
                my_config_label = my_config.label

        city_norm = _norm_city(city_raw)
        wanted_norm = _match_norm(wanted).strip()
        tier_rank = {"HOT": 0, "CHECK": 1, "WATCH": 2, "RISK": 3, "SKIP": 4}
        offers = []
        seen = set()
        seen_other = set()
        other_cities = 0
        exchange_re = re.compile(r"обмен|обменя|мена\b|поменя|бартер|рассмотрю обмен", re.IGNORECASE)

        for deal in deals:
            listing = deal.listing
            if (
                deal.flags.is_sold
                or deal.flags.price_bait
                or deal.flags.is_parts
                or deal.flags.is_fake
                or deal.flags.is_locked
                or deal.flags.is_rental
                or deal.flags.is_accessory
            ):
                continue
            haystack = _match_norm(
                " ".join(
                    [
                        deal.config.label if deal.config else "",
                        listing.title,
                        (listing.description or "")[:300],
                    ]
                )
            )
            if not all(token in haystack for token in wanted_tokens):
                continue
            dedupe_key = (
                deal.config.label if deal.config else listing.title,
                listing.price,
                listing.city,
                listing.title,
            )
            if _norm_city(listing.city) != city_norm:
                if dedupe_key not in seen_other:
                    seen_other.add(dedupe_key)
                    other_cities += 1
                continue
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            description = (listing.description or "").strip()
            exchange_ready = bool(exchange_re.search(f"{listing.title} {description}"))
            config_norm = _match_norm(deal.config.label if deal.config else listing.title).strip()
            exact_match = bool(wanted_norm and (wanted_norm in config_norm or config_norm in wanted_norm))
            topup = round(listing.price - my_value) if my_value is not None else None
            offers.append(
                {
                    "id": listing.id,
                    "config": deal.config.label if deal.config else listing.title,
                    "title": listing.title,
                    "price": listing.price,
                    "market": round(deal.adjusted_market or deal.market_base or 0) or None,
                    "city": listing.city,
                    "condition": listing.extra.get("condition") or "Б/у",
                    "description": description[:220],
                    "seller_rating": listing.seller_rating,
                    "seller_reviews": listing.seller_reviews,
                    "url": listing.url,
                    "tier": deal.tier,
                    "risk_level": deal.risk_level,
                    "score": round(deal.score or 0, 0),
                    "exchange_ready": exchange_ready,
                    "exact_match": exact_match,
                    "photo": _listing_photos(listing.extra)[0] if _listing_photos(listing.extra) else "",
                    "topup": topup,
                }
            )

        offers.sort(
            key=lambda item: (
                0 if item["exact_match"] else 1,
                0 if item["exchange_ready"] else 1,
                tier_rank.get(item["tier"], 5),
                -float(item["score"] or 0),
                item["price"],
            )
        )
        self._send_json(
            {
                "ok": True,
                "city": city_raw.strip(),
                "wanted": wanted,
                "condition": condition_label,
                "my": {
                    "title": my_title,
                    "config": my_config_label,
                    "market": round(my_market) if my_market else None,
                    "coefficient": coef,
                    "estimated_value": round(my_value) if my_value else None,
                },
                "offers": offers[:12],
                "total_city": len(offers),
                "other_cities": other_cities,
            }
        )

    def _handle_ingest(self, admin: bool = False) -> None:
        """Принимает выгрузку карточек из Chrome (avito.ru) и обновляет живую выборку."""
        if admin:
            if not self._is_admin():
                self._send_json({"error": "Требуется вход владельца"}, 401)
                return
        elif not self._cors_allowed():
            self._send_json({"error": "Origin not allowed"}, 403, cors=True)
            return
        payload, error = self._read_json()
        if error or payload is None:
            self._send_json({"error": error or "Некорректный запрос"}, 400, cors=True)
            return

        rows = payload.get("listings")
        if not isinstance(rows, list) or not rows:
            self._send_json({"error": "Нужен непустой список listings"}, 400, cors=True)
            return
        if len(rows) > 300:
            self._send_json({"error": "За один раз можно принять до 300 объявлений"}, 413, cors=True)
            return

        query = str(payload.get("query") or "").strip()[:120]
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        cleaned: list[dict] = []
        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                self._send_json({"error": f"Строка {index + 1}: ожидался объект"}, 400, cors=True)
                return
            title = str(row.get("title") or "").strip()[:300]
            try:
                price = int(round(float(row.get("price"))))
            except (TypeError, ValueError):
                price = 0
            if not title or price <= 0:
                continue
            condition = str(row.get("condition") or "").strip()[:60]
            description = str(row.get("description") or "").strip()[:1000]
            if re.match(r"^(новое|новый|новая|новые|запечатан)", condition, re.IGNORECASE):
                continue
            if re.search(
                r"новое оригинальное устройство|новый в упаковке|запечатан|не активирован|заводск\w* упаковк",
                description,
                re.IGNORECASE,
            ):
                continue
            url = _safe_avito_url(row.get("url"))
            listing_id = str(row.get("id") or "").strip()[:64]
            if not listing_id:
                match = re.search(r"[_-](\d{5,})$", url)
                listing_id = match.group(1) if match else f"avito-{uuid.uuid4().hex[:12]}"
            item = {
                "id": listing_id,
                "title": title,
                "price": price,
                "description": description,
                "url": url,
                "city": _city_from_url(url) or str(row.get("city") or "Россия").strip()[:80] or "Россия",
                "condition": condition or "Б/у",
                "source": "avito",
                "collected_at": now,
                "first_seen_at": now,
                "last_seen_at": now,
            }
            photos = _listing_photos(row)
            if photos:
                item["photo"] = photos[0]
                item["photos"] = photos
            for key in ("seller_rating", "seller_reviews"):
                value = row.get(key)
                if value is None or str(value).strip() == "":
                    continue
                try:
                    item[key] = (
                        max(0.0, min(5.0, float(value)))
                        if key == "seller_rating"
                        else max(0, int(float(value)))
                    )
                except (TypeError, ValueError):
                    pass
            cleaned.append(item)

        if not cleaned:
            self._send_json({"error": "Ни одной корректной карточки (нужны title и price > 0)"}, 400, cors=True)
            return

        with LIVE_LOCK:
            doc = _load_live_doc()
            existing: dict[str, dict] = {
                str(row.get("id")): row for row in doc.get("listings", []) if isinstance(row, dict)
            }
            added = 0
            updated = 0
            candidate_ids: set[str] = set()
            compare_keys = ("title", "price", "description", "url", "city", "condition", "seller_rating", "seller_reviews", "photo", "photos")
            for item in cleaned:
                lid = item["id"]
                if lid in existing:
                    old = existing[lid]
                    old_price = int(float(old.get("price") or 0))
                    changed = any((old.get(key) or None) != (item.get(key) or None) for key in compare_keys)
                    if changed:
                        updated += 1
                        if "photos" not in item:
                            # Новый снимок без фото не должен стирать уже сохранённые фото.
                            item = {k: v for k, v in item.items() if k not in ("photo", "photos")}
                        existing[lid].update(item)
                        try:
                            new_price = int(float(item.get("price") or 0))
                        except (TypeError, ValueError):
                            new_price = old_price
                        if new_price != old_price:
                            # История цен: храним прошлую цену и момент, когда она была актуальна.
                            history = existing[lid].get("price_history")
                            history = history if isinstance(history, list) else []
                            history.append(
                                {
                                    "price": old_price,
                                    "at": old.get("last_seen_at") or old.get("collected_at") or now,
                                }
                            )
                            existing[lid]["price_history"] = history[-20:]
                            existing[lid]["price_before"] = old_price
                        if new_price < old_price:
                            candidate_ids.add(lid)
                    existing[lid]["last_seen_at"] = now
                    existing[lid].setdefault(
                        "first_seen_at", old.get("first_seen_at") or old.get("collected_at") or now
                    )
                else:
                    existing[lid] = item
                    added += 1
                    candidate_ids.add(lid)
            listings = list(existing.values())
            meta = doc.get("meta") if isinstance(doc.get("meta"), dict) else {}
            queries = meta.get("queries") if isinstance(meta.get("queries"), list) else []
            if query and query not in queries:
                queries.append(query)
            meta.update(
                {
                    "source": "avito.ru (б/у, все города; сбор через Chrome пользователя)",
                    "collected_at": now,
                    "city": "Россия",
                    "queries": queries,
                    "count": len(listings),
                }
            )
            _save_json_file(LIVE_FILE, {"meta": meta, "listings": listings})
            _refresh_live_summary(meta, len(listings))
            # База изменилась: сбрасываем дисковые кэши, разбор и алерты — в фоне.
            _invalidate_base_caches()
            pending_candidates = set(candidate_ids)

        _schedule_update(pending_candidates, now, "monitor", limit=5 if pending_candidates else 0, total=len(listings))

        self._send_json(
            {
                "ok": True,
                "query": query,
                "added": added,
                "updated": updated,
                "total": len(listings),
                "queries": queries,
                "alerts": [],
                "warming": bool(pending_candidates),
            },
            cors=True,
        )

    def _read_raw_body(self, max_bytes: int) -> tuple[bytes | None, str | None]:
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None, "Некорректный Content-Length"
        if size <= 0:
            return None, "Пустой запрос"
        if size > max_bytes:
            return None, f"Слишком большой запрос (максимум {max_bytes // 1_000_000} МБ)"
        data = self.rfile.read(size)
        if "gzip" in (self.headers.get("Content-Encoding") or "").lower():
            try:
                data = gzip.decompress(data)
            except OSError:
                return None, "Некорректный gzip"
        return data, None

    def _handle_admin_telegram_test(self) -> None:
        if not self._is_admin():
            self._send_json({"error": "Требуется вход владельца"}, 401)
            return
        token, channel = _telegram_config()
        if not token or not channel:
            self._send_json({"error": "Сначала укажи токен бота и канал и нажми «Сохранить»."}, 400)
            return
        ok, status = _send_telegram(
            "FlipScope: тестовое сообщение. Канал подключён — сюда будут приходить горячие лоты и лоты с упавшей ценой.",
            "",
        )
        if ok:
            self._send_json({"ok": True, "status": status})
        else:
            hint = ""
            if "chat not found" in status.lower():
                hint = " Проверь имя канала и что бот добавлен администратором канала."
            elif "not enough rights" in status.lower() or "forbidden" in status.lower():
                hint = " Выдай боту права администратора канала (публикация сообщений)."
            self._send_json({"error": f"Telegram не принял сообщение: {status}.{hint}"}, 400)

    def _handle_admin_telegram_digest(self) -> None:
        if not self._is_admin():
            self._send_json({"error": "Требуется вход владельца"}, 401)
            return
        result = _maybe_send_hot_digest(force=True)
        if result.get("status") == "ok":
            self._send_json(
                {
                    "ok": True,
                    "sent": int(result.get("sent") or 0),
                    "photos": int(result.get("photos") or 0),
                    "titles": result.get("titles") or [],
                    "photo_errors": result.get("photo_errors") or [],
                    "failed": result.get("failed") or [],
                    "sent_at": result.get("sent_at") or "",
                }
            )
        elif result.get("status") == "empty":
            self._send_json({"ok": True, "sent": 0, "message": result.get("message") or "Новых горячих лотов нет."})
        else:
            self._send_json({"error": result.get("message") or result.get("error") or "Не удалось отправить подборку"}, 400)

    def _handle_admin_snapshot(self) -> None:
        """Полная загрузка нового снимка avito_live.json (обычный JSON или gzip)."""
        if not self._is_admin():
            self._send_json({"error": "Требуется вход владельца"}, 401)
            return
        raw, error = self._read_raw_body(SNAPSHOT_MAX_BODY)
        if error or raw is None:
            self._send_json({"error": error or "Пустой запрос"}, 400)
            return
        try:
            doc = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json({"error": "Файл не похож на JSON снимка базы."}, 400)
            return
        if isinstance(doc, list):
            doc = {"meta": {}, "listings": doc}
        if not isinstance(doc, dict) or not isinstance(doc.get("listings"), list):
            self._send_json({"error": "В файле нет списка listings — это не снимок базы FlipScope."}, 400)
            return
        rows = doc["listings"][:80_000]
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat(timespec="seconds")
        uploaded_meta = doc.get("meta") if isinstance(doc.get("meta"), dict) else {}

        with LIVE_LOCK:
            old_doc = _load_live_doc()
            old_by_id = {str(row.get("id")): row for row in old_doc.get("listings", []) if isinstance(row, dict) and row.get("id")}
            cleaned: list[dict] = []
            seen: set[str] = set()
            candidate_ids: set[str] = set()
            added = 0
            updated = 0
            for index, row in enumerate(rows):
                if not isinstance(row, dict):
                    continue
                title = str(row.get("title") or "").strip()[:300]
                try:
                    price = int(round(float(row.get("price"))))
                except (TypeError, ValueError):
                    price = 0
                if not title or price <= 0:
                    continue
                lid = str(row.get("id") or "").strip()[:64] or f"avito-{uuid.uuid4().hex[:12]}"
                if lid in seen:
                    continue
                seen.add(lid)
                item = dict(row)
                item["id"] = lid
                item["title"] = title
                item["price"] = price
                if not item.get("city"):
                    item["city"] = _city_from_url(str(item.get("url") or "")) or "Россия"
                item["source"] = "avito"
                old = old_by_id.get(lid)
                if isinstance(old, dict):
                    old_price = int(float(old.get("price") or 0))
                    history = old.get("price_history") if isinstance(old.get("price_history"), list) else []
                    if old_price and old_price != price:
                        history = list(history) + [
                            {"price": old_price, "at": old.get("last_seen_at") or old.get("collected_at") or now}
                        ]
                        item["price_history"] = history[-20:]
                        item["price_before"] = old_price
                        if price < old_price:
                            candidate_ids.add(lid)
                    else:
                        if history:
                            item["price_history"] = history
                        if old.get("price_before") and "price_before" not in item:
                            item["price_before"] = old.get("price_before")
                    item["first_seen_at"] = old.get("first_seen_at") or old.get("collected_at") or now
                    if not item.get("collected_at"):
                        item["collected_at"] = old.get("collected_at") or now
                    if not item.get("photo") and old.get("photo") and not item.get("photos"):
                        item["photo"] = old.get("photo")
                        if old.get("photos"):
                            item["photos"] = old.get("photos")
                    updated += 1
                else:
                    item["first_seen_at"] = now
                    if not item.get("collected_at"):
                        item["collected_at"] = now
                    added += 1
                    candidate_ids.add(lid)
                item["last_seen_at"] = now
                cleaned.append(item)

            if len(cleaned) < 50:
                self._send_json({"error": "В снимке слишком мало корректных объявлений (нужно минимум 50)."}, 400)
                return

            old_meta = old_doc.get("meta") if isinstance(old_doc.get("meta"), dict) else {}
            queries = old_meta.get("queries") if isinstance(old_meta.get("queries"), list) else []
            for query in uploaded_meta.get("queries") or []:
                if isinstance(query, str) and query and query not in queries:
                    queries.append(query)
            collected_at = str(uploaded_meta.get("collected_at") or "").strip()
            if not collected_at or _parse_iso(collected_at) is None:
                collected_at = now
            meta = dict(uploaded_meta)
            meta.update(
                {
                    "source": str(uploaded_meta.get("source") or "avito.ru (б/у, все города)")[:200],
                    "collected_at": collected_at,
                    "uploaded_at": now,
                    "city": "Россия",
                    "queries": queries[-2000:],
                    "count": len(cleaned),
                }
            )
            _save_json_file(LIVE_FILE, {"meta": meta, "listings": cleaned})
            _refresh_live_summary(meta, len(cleaned))
            _invalidate_base_caches()
            pending_candidates = set(candidate_ids)

        _update_snapshot_status(
            source="upload",
            at=now,
            collected_at=collected_at,
            added=added,
            updated=updated,
            total=len(cleaned),
            new_candidates=len(pending_candidates),
            warming=True,
            alerts=0,
            finished_at=None,
            error=None,
        )
        _schedule_update(pending_candidates, now, "upload", limit=4, total=len(cleaned))
        self._send_json(
            {
                "ok": True,
                "total": len(cleaned),
                "added": added,
                "updated": updated,
                "candidates": len(pending_candidates),
                "collected_at": collected_at,
                "warming": True,
                "message": "Снимок загружен. Каталог и разбор обновляются в фоне (обычно 10–60 секунд), алерты уйдут в Telegram-канал.",
            }
        )

    def _require_account(self) -> str | None:
        account_id, _ = self._account_context()
        if not account_id:
            self._send_json({"error": "Войди в аккаунт, чтобы пользоваться кабинетом.", "login_required": True}, 401)
            return None
        return account_id

    def _handle_journal_get(self) -> None:
        account_id = self._require_account()
        if not account_id:
            return
        items = [_journal_item_payload(x) for x in JOURNAL_STORE.list(account_id)]
        self._send_json({"ok": True, "items": items, "summary": _journal_summary(items)})

    def _handle_journal_save(self) -> None:
        account_id = self._require_account()
        if not account_id:
            return
        payload, error = self._read_json()
        if error or payload is None:
            self._send_json({"error": error or "Некорректный запрос"}, 400)
            return
        title = str(payload.get("title") or "").strip()[:160]
        if not title:
            self._send_json({"error": "Укажи модель или название сделки."}, 400)
            return
        status = str(payload.get("status") or "bought")
        if status not in JOURNAL_STATUSES:
            status = "bought"
        buy = _int_price(payload.get("buy_price"), 0) or 0
        extra = _int_price(payload.get("extra_costs"), 0) or 0
        sell = _int_price(payload.get("sell_price"), None)
        if status == "sold" and sell is None:
            self._send_json({"error": "Укажи цену продажи, чтобы закрыть сделку."}, 400)
            return
        existing = {x.get("id"): x for x in JOURNAL_STORE.list(account_id)}
        item_id = str(payload.get("id") or "").strip()[:24]
        prev = existing.get(item_id) if item_id else None
        if prev is None:
            if len(existing) >= 300:
                self._send_json({"error": "В журнале уже 300 сделок — удали старые, чтобы добавить новую."}, 400)
                return
            item_id = uuid.uuid4().hex[:10]
            prev = {}
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat(timespec="seconds")
        item = {
            "id": item_id,
            "title": title,
            "buy_price": buy,
            "extra_costs": extra,
            "sell_price": sell,
            "status": status,
            "city": str(payload.get("city") or "").strip()[:60],
            "note": str(payload.get("note") or "").strip()[:500],
            "created_at": prev.get("created_at") or now,
            "updated_at": now,
            "sold_at": (prev.get("sold_at") or now) if status == "sold" else None,
        }
        JOURNAL_STORE.upsert(account_id, item, limit=300)
        items = [_journal_item_payload(x) for x in JOURNAL_STORE.list(account_id)]
        self._send_json({"ok": True, "item": _journal_item_payload(item), "items": items, "summary": _journal_summary(items)})

    def _handle_journal_delete(self) -> None:
        account_id = self._require_account()
        if not account_id:
            return
        payload, error = self._read_json()
        if error or payload is None:
            self._send_json({"error": error or "Некорректный запрос"}, 400)
            return
        item_id = str(payload.get("id") or "").strip()[:24]
        if not item_id or not JOURNAL_STORE.delete(account_id, item_id):
            self._send_json({"error": "Сделка не найдена"}, 404)
            return
        items = [_journal_item_payload(x) for x in JOURNAL_STORE.list(account_id)]
        self._send_json({"ok": True, "items": items, "summary": _journal_summary(items)})

    def _handle_watchlist_get(self) -> None:
        account_id = self._require_account()
        if not account_id:
            return
        raw_items = WATCH_STORE.list(account_id)
        linked = bool(_watch_chat_id(account_id))
        available = bool(_telegram_config()[0])
        if not raw_items:
            self._send_json({"ok": True, "items": [], "total_matches": 0, "new_matches": 0, "telegram_linked": linked, "telegram_available": available})
            return
        deals = _live_deals()
        out = []
        total_new = 0
        updated_items: list[dict] = []
        for raw_item in raw_items:
            item = dict(raw_item)
            tokens = _normalize_query(str(item.get("query") or ""))
            max_price = float(item.get("max_price") or 0)
            city_norm = _norm_city(item.get("city")) if item.get("city") else ""
            seen = set(str(x) for x in (item.get("seen_ids") or []))
            matches = [d for d in deals if tokens and _watch_matches(d, tokens, max_price, city_norm)]
            matches.sort(key=lambda d: (float(d.listing.price or 0), -(float(d.profit or 0))))
            new_count = sum(1 for d in matches if str(d.listing.id) not in seen)
            total_new += new_count
            seen.update(str(d.listing.id) for d in matches)
            item["seen_ids"] = sorted(seen)[-400:]
            updated_items.append(item)
            out.append(
                {
                    **_watch_item_payload(item),
                    "matches": [_watch_match_payload(d) for d in matches[:6]],
                    "matches_total": len(matches),
                    "new_count": new_count,
                }
            )
        WATCH_STORE.replace(account_id, updated_items)
        self._send_json(
            {
                "ok": True,
                "items": out,
                "total_matches": sum(i["matches_total"] for i in out),
                "new_matches": total_new,
                "telegram_linked": linked,
                "telegram_available": available,
            }
        )

    def _handle_watchlist_save(self) -> None:
        account_id = self._require_account()
        if not account_id:
            return
        payload, error = self._read_json()
        if error or payload is None:
            self._send_json({"error": error or "Некорректный запрос"}, 400)
            return
        query = str(payload.get("query") or "").strip()[:120]
        if len(query) < 2:
            self._send_json({"error": "Укажи модель или запрос — например, Vivo X300 Pro."}, 400)
            return
        max_price = _int_price(payload.get("max_price"), 0) or 0
        city = str(payload.get("city") or "").strip()[:80]
        existing = {x.get("id"): x for x in WATCH_STORE.list(account_id)}
        item_id = str(payload.get("id") or "").strip()[:24]
        prev = existing.get(item_id) if item_id else None
        if prev is None:
            if len(existing) >= 30:
                self._send_json({"error": "Можно вести до 30 наблюдений — удали лишние."}, 400)
                return
            item_id = uuid.uuid4().hex[:10]
            prev = {}
        item = {
            "id": item_id,
            "query": query,
            "max_price": max_price,
            "city": city,
            "created_at": prev.get("created_at") or datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "notified_ids": prev.get("notified_ids") or [],
            "seen_ids": prev.get("seen_ids") or [],
        }
        WATCH_STORE.upsert(account_id, item, limit=30)
        self._send_json({"ok": True, "item": _watch_item_payload(item)})

    def _handle_watchlist_delete(self) -> None:
        account_id = self._require_account()
        if not account_id:
            return
        payload, error = self._read_json()
        if error or payload is None:
            self._send_json({"error": error or "Некорректный запрос"}, 400)
            return
        item_id = str(payload.get("id") or "").strip()[:24]
        if not item_id or not WATCH_STORE.delete(account_id, item_id):
            self._send_json({"error": "Наблюдение не найдено"}, 404)
            return
        self._send_json({"ok": True})

    def _handle_telegram_link(self) -> None:
        account_id = self._require_account()
        if not account_id:
            return
        token, _channel = _telegram_config()
        if not token:
            self._send_json({"error": "Telegram-бот ещё не настроен. Владелец подключает его в админке."}, 400)
            return
        username = _telegram_bot_username(token)
        if not username:
            self._send_json({"error": "Не удалось получить имя бота — проверь токен в админке."}, 400)
            return
        code = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(10))
        now_ts = time.time()
        with TG_LOCK:
            store = _load_tg_store()
            codes = store.setdefault("codes", {})
            for stale in [k for k, v in codes.items() if not isinstance(v, dict) or float(v.get("expires_at") or 0) <= now_ts]:
                codes.pop(stale, None)
            codes[code] = {"account_id": account_id, "expires_at": now_ts + 900}
            store["codes"] = codes
            store.setdefault("bot", {})["username"] = username
            _save_json_file(TG_LINKS_FILE, store)
            linked = isinstance((store.get("accounts") or {}).get(account_id), dict)
        self._send_json({"ok": True, "url": f"https://t.me/{username}?start={code}", "linked": linked})

    def _handle_admin_login(self) -> None:
        if not ADMIN_PASSWORD:
            self._send_json({"error": "ADMIN_PASSWORD не задан в .env — вход владельца отключён."}, 503)
            return
        payload, error = self._read_json()
        if error or payload is None:
            self._send_json({"error": error or "Некорректный запрос"}, 400)
            return
        ip = self.client_address[0] if self.client_address else "?"
        throttle_key = f"admin:{ip}"
        if _auth_blocked(throttle_key):
            self._send_json({"error": "Слишком много попыток входа. Подожди 10 минут."}, 429)
            return
        password = str(payload.get("password") or "")
        if not hmac.compare_digest(password, ADMIN_PASSWORD):
            _auth_fail(throttle_key)
            time.sleep(0.35)
            self._send_json({"error": "Неверный пароль"}, 401)
            return
        _auth_clear(throttle_key)
        token = secrets.token_urlsafe(32)
        with ADMIN_LOCK:
            now = time.time()
            for existing, expires in list(ADMIN_TOKENS.items()):
                if expires <= now:
                    ADMIN_TOKENS.pop(existing, None)
            ADMIN_TOKENS[token] = now + ADMIN_TOKEN_TTL
        self._send_json({"ok": True}, cookies=[self._admin_cookie(token)])

    def _handle_admin_logout(self) -> None:
        token = self._admin_token()
        if token:
            with ADMIN_LOCK:
                ADMIN_TOKENS.pop(token, None)
        self._send_json({"ok": True}, cookies=[self._admin_cookie("", max_age=0)])

    def _handle_admin_settings(self) -> None:
        if not self._is_admin():
            self._send_json({"error": "Требуется вход владельца"}, 401)
            return
        payload, error = self._read_json()
        if error or payload is None:
            self._send_json({"error": error or "Некорректный запрос"}, 400)
            return
        settings = _load_settings()
        for key in ("contact_telegram", "contact_whatsapp", "contact_vk", "card_number", "card_holder"):
            if key in payload:
                value = str(payload.get(key) or "").strip()[:200]
                if key == "contact_telegram":
                    value = re.sub(r"^https?://t\.me/", "", value).strip("/")
                    value = value.lstrip("@")
                if key == "contact_whatsapp":
                    value = re.sub(r"[^\d+]", "", value)
                settings[key] = value
        for key in ("price_30", "price_90"):
            if key in payload:
                try:
                    value = int(float(payload.get(key)))
                except (TypeError, ValueError):
                    self._send_json({"error": "Цена должна быть числом"}, 400)
                    return
                if value < 1 or value > 1_000_000:
                    self._send_json({"error": "Цена вне диапазона"}, 400)
                    return
                settings[key] = value
        if "telegram_channel" in payload:
            value = str(payload.get("telegram_channel") or "").strip()[:160]
            if value.startswith("http://") or value.startswith("https://") or "t.me/" in value:
                value = re.sub(r"^https?://(t\.me|telegram\.me)/", "", value).strip("/")
            value = value.lstrip("@")
            settings["telegram_channel"] = ("@" + value) if value and not value.lstrip("-").isdigit() else value
        if payload.get("telegram_clear_token"):
            settings["telegram_bot_token"] = ""
        elif "telegram_bot_token" in payload:
            value = str(payload.get("telegram_bot_token") or "").strip()[:200]
            if value:
                settings["telegram_bot_token"] = value
        if "tg_digest_enabled" in payload:
            settings["tg_digest_enabled"] = _as_bool(payload.get("tg_digest_enabled"), True)
        if "tg_digest_minutes" in payload:
            try:
                minutes = int(float(payload.get("tg_digest_minutes")))
            except (TypeError, ValueError):
                self._send_json({"error": "Интервал подборки должен быть числом минут"}, 400)
                return
            if minutes < 15 or minutes > 1440:
                self._send_json({"error": "Интервал подборки — от 15 до 1440 минут"}, 400)
                return
            settings["tg_digest_minutes"] = minutes
        if "tg_digest_limit" in payload:
            try:
                limit = int(float(payload.get("tg_digest_limit")))
            except (TypeError, ValueError):
                self._send_json({"error": "Число лотов в подборке должно быть числом"}, 400)
                return
            if limit < 1 or limit > 10:
                self._send_json({"error": "В подборке может быть от 1 до 10 лотов"}, 400)
                return
            settings["tg_digest_limit"] = limit
        _save_json_file(SETTINGS_FILE, settings)
        self._send_json({"ok": True, "settings": _admin_settings_view(), "public": _public_config()})

    def _handle_admin_create_code(self) -> None:
        if not self._is_admin():
            self._send_json({"error": "Требуется вход владельца"}, 401)
            return
        payload, error = self._read_json()
        if error or payload is None:
            self._send_json({"error": error or "Некорректный запрос"}, 400)
            return
        try:
            days = int(float(payload.get("days")))
            price = int(float(payload.get("price")))
        except (TypeError, ValueError):
            self._send_json({"error": "Укажи срок в днях и цену числом"}, 400)
            return
        if days < 1 or days > 3650:
            self._send_json({"error": "Срок должен быть от 1 до 3650 дней"}, 400)
            return
        if price < 0 or price > 1_000_000:
            self._send_json({"error": "Цена вне диапазона"}, 400)
            return
        buyer = str(payload.get("buyer") or "").strip()[:120]
        note = str(payload.get("note") or "").strip()[:240]
        now = datetime.now(timezone.utc)
        with CODES_LOCK:
            codes = _load_codes()
            code = _generate_code(codes)
            entry = {
                "days": days,
                "price": price,
                "buyer": buyer,
                "note": note,
                "created_at": now.isoformat(timespec="seconds"),
                "expires_at": (now + timedelta(days=CODE_TTL_DAYS)).isoformat(timespec="seconds"),
                "used_by": None,
                "used_at": None,
                "revoked": False,
            }
            codes[code] = entry
            _save_codes(codes)
        self._send_json({"ok": True, "code": code, "entry": entry})

    def _handle_admin_revoke_code(self) -> None:
        if not self._is_admin():
            self._send_json({"error": "Требуется вход владельца"}, 401)
            return
        payload, error = self._read_json()
        if error or payload is None:
            self._send_json({"error": error or "Некорректный запрос"}, 400)
            return
        code = str(payload.get("code") or "").strip().upper()
        reason = str(payload.get("reason") or "").strip()[:200]
        with CODES_LOCK:
            codes = _load_codes()
            entry = codes.get(code)
            if not isinstance(entry, dict):
                self._send_json({"error": "Код не найден"}, 404)
                return
            # Отзыв работает и для активированного кода: доступ покупателя останавливается,
            # а клиент видит статус «Подписка отозвана» и причину (сессии сохраняем для показа статуса).
            if entry.get("used_by_account"):
                ACCOUNTS.revoke(str(entry.get("used_by_account")), reason)
            elif entry.get("used_by"):
                USAGE.revoke(str(entry.get("used_by")), reason, mark_revoked=True)
            entry["revoked"] = True
            entry["revoked_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            entry["revoke_reason"] = reason
            _save_codes(codes)
        self._send_json({"ok": True, "code": code, "status": _code_status(entry), "reason": reason})

    def _handle_login(self) -> None:
        client_id, is_new = self._cookie_client()
        set_client = client_id if is_new else None
        payload, error = self._read_json()
        if error or payload is None:
            self._send_json({"error": error or "Некорректный запрос"}, 400, set_client=set_client)
            return
        login_clean, password_text, validation_error = _validate_credentials(payload.get("login"), payload.get("password"))
        if validation_error:
            self._send_json({"error": validation_error}, 400, set_client=set_client)
            return
        ip = self.client_address[0] if self.client_address else "?"
        throttle_key = f"login:{ip}:{login_clean.lower()}"
        if _auth_blocked(throttle_key):
            self._send_json({"error": "Слишком много попыток входа. Подожди 10 минут."}, 429, set_client=set_client)
            return
        account_id = ACCOUNTS.authenticate(login_clean, password_text)
        if not account_id:
            _auth_fail(throttle_key)
            self._send_json({"error": "Неверный логин или пароль."}, 401, set_client=set_client)
            return
        _auth_clear(throttle_key)
        token = secrets.token_urlsafe(32)
        ACCOUNTS.add_device(account_id, token, self.headers.get("User-Agent", ""))
        usage = self._usage_for(client_id, account_id)
        self._send_json(
            {"ok": True, "session": token, "usage": usage},
            set_client=set_client,
            cookies=[self._session_cookie(token)],
        )

    def _handle_logout(self) -> None:
        client_id, is_new = self._cookie_client()
        token = self._session_token()
        if token:
            ACCOUNTS.remove_device(token)
        usage = self._usage_for(client_id, None)
        self._send_json(
            {"ok": True, "session": "", "usage": usage},
            set_client=client_id if is_new else None,
            cookies=[self._clear_session_cookie()],
        )

    def _handle_activate(self) -> None:
        client_id, is_new = self._cookie_client()
        set_client = client_id if is_new else None
        payload, error = self._read_json()
        if error or payload is None:
            self._send_json({"error": error or "Некорректный запрос"}, 400, set_client=set_client)
            return
        raw_code = str(payload.get("code") or "").strip()
        normalized = raw_code.upper()
        if not raw_code:
            self._send_json({"error": "Введи код активации"}, 400, set_client=set_client)
            return
        session_account, session_token = self._account_context()
        if normalized == PROMO_CODE:
            USAGE.activate_promo(client_id, raw_code)
            usage = self._usage_for(client_id, session_account)
            self._send_json({"ok": True, "promo": True, "usage": usage}, set_client=set_client)
            return

        ip = self.client_address[0] if self.client_address else "?"
        login_clean, password_text, validation_error = _validate_credentials(payload.get("login"), payload.get("password"))
        result: dict | None = None
        status = 200
        cookies: list[str] | None = None
        with CODES_LOCK:
            codes = _load_codes()
            entry = codes.get(normalized)
            if not isinstance(entry, dict):
                result = {"error": "Код не найден. Проверь написание или свяжись с владельцем."}
                status = 400
            elif entry.get("revoked"):
                result = {"error": "Код отозван владельцем."}
                status = 400
            elif entry.get("used_by_account"):
                result = {"error": "Этот код уже привязан к аккаунту. Поделиться им нельзя — нужен новый код."}
                status = 400
            else:
                legacy_uid = str(entry.get("used_by") or "")
                legacy_usage = USAGE.snapshot(legacy_uid) if legacy_uid else None
                legacy_active = bool(legacy_uid and legacy_usage and legacy_usage.get("subscribed"))
                try:
                    days = max(1, int(entry.get("days") or 30))
                except (TypeError, ValueError):
                    days = 30
                plan_name = f"{days} дней"
                now = datetime.now(timezone.utc)
                if legacy_uid and not legacy_active:
                    result = {"error": "Этот код уже использован. Если нужна помощь — напиши владельцу."}
                    status = 400
                else:
                    expires = _parse_iso(entry.get("expires_at"))
                    if not legacy_active and expires and expires <= now:
                        result = {"error": "Срок действия кода истёк. Попроси владельца выдать новый."}
                        status = 400
                    else:
                        account_id = session_account if session_account and ACCOUNTS.snapshot(session_account) else None
                        token = session_token if account_id else ""
                        add_device = False
                        if not account_id:
                            if not str(payload.get("login") or "").strip() or not str(payload.get("password") or ""):
                                result = {
                                    "error": "Введи логин и пароль — код привяжется к аккаунту, и подписку нельзя будет передать другому.",
                                    "need_credentials": True,
                                }
                                status = 400
                            elif validation_error:
                                result = {"error": validation_error}
                                status = 400
                            elif payload.get("register") and ACCOUNTS.has_login(login_clean):
                                result = {"error": "Этот логин уже занят. Войди в аккаунт или придумай другой логин."}
                                status = 409
                            else:
                                throttle_key = f"activate:{ip}:{login_clean.lower()}"
                                if _auth_blocked(throttle_key):
                                    result = {"error": "Слишком много попыток. Подожди 10 минут."}
                                    status = 429
                                else:
                                    account_id, account_error = ACCOUNTS.ensure_account(login_clean, password_text)
                                    if account_error or not account_id:
                                        _auth_fail(throttle_key)
                                        result = {"error": account_error or "Не удалось создать аккаунт"}
                                        status = 401
                                    else:
                                        _auth_clear(throttle_key)
                                        token = secrets.token_urlsafe(32)
                                        add_device = True
                        if result is None and account_id:
                            if legacy_active:
                                ACCOUNTS.grant(
                                    account_id,
                                    plan=str(legacy_usage.get("plan") or plan_name),
                                    use_until=legacy_usage.get("subscribed_until"),
                                )
                                USAGE.revoke(legacy_uid, mark_revoked=False)
                            else:
                                ACCOUNTS.grant(account_id, days=days, plan=plan_name)
                            if add_device:
                                ACCOUNTS.add_device(account_id, token, self.headers.get("User-Agent", ""))
                            account_snapshot = ACCOUNTS.snapshot(account_id)
                            entry["used_by"] = account_id
                            entry["used_by_account"] = account_id
                            entry["used_at"] = now.isoformat(timespec="seconds")
                            entry["used_login"] = account_snapshot["login"] if account_snapshot else ""
                            _save_codes(codes)
                            usage = self._usage_for(client_id, account_id)
                            cookies = [self._session_cookie(token)]
                            result = {
                                "ok": True,
                                "promo": False,
                                "days": days,
                                "plan": account_snapshot["plan"] if account_snapshot else plan_name,
                                "usage": usage,
                                "session": token,
                                "account": {"login": account_snapshot["login"]} if account_snapshot else None,
                                "migrated": bool(legacy_active),
                            }
        if result is None:
            result = {"error": "Не удалось активировать код"}
            status = 400
        self._send_json(result, status, set_client=set_client, cookies=cookies)


def main() -> None:
    print(f"FlipScope открыт: http://{HOST}:{PORT}")
    print(f"Бесплатных поисков: {FREE_LIMIT}. Демо-промокод для безлимита: {PROMO_CODE}")
    print("Остановить сервер: Ctrl+C")
    try:
        summary = _live_summary()
        _cities_payload()
        print(f"Живая база: {summary['count']} лотов; сводка и города готовы")
    except Exception as exc:  # noqa: BLE001
        print("Не удалось подготовить сводку базы:", str(exc)[:160])
    threading.Thread(target=_update_worker_loop, name="flipscope-update", daemon=True).start()
    threading.Thread(target=_telegram_bot_loop, name="flipscope-tg-bot", daemon=True).start()
    threading.Thread(target=_telegram_digest_loop, name="flipscope-tg-digest", daemon=True).start()
    ThreadingHTTPServer((HOST, PORT), AppHandler).serve_forever()


if __name__ == "__main__":
    main()
