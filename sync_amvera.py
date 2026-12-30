"""Загружает локальный снимок data/avito_live.json на Amvera через админку.

Примеры:
  .\\.venv\\Scripts\\python.exe sync_amvera.py                 # загрузить снимок сейчас
  .\\.venv\\Scripts\\python.exe sync_amvera.py --if-changed    # только если файл изменился

Пароль админки берётся из переменной AMVERA_ADMIN_PASSWORD, FLIPSCOPE_ADMIN_PASSWORD
или ADMIN_PASSWORD (в том числе из локального .env).
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_SERVER = "https://flipscope-vaakuum.msk1.amvera.tech"
DEFAULT_FILE = ROOT / "data" / "avito_live.json"
STATE_FILE = ROOT / "data" / "amvera_sync_state.json"
LOG_FILE = ROOT / "data" / "amvera_sync.log"


def load_dotenv() -> None:
    path = ROOT / ".env"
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


def log(message: str) -> None:
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {message}"
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print(line)
    try:
        with LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass


def request_json(opener, url: str, payload: dict | None = None, timeout: float = 60.0) -> tuple[int, dict]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    headers = {"User-Agent": "FlipScopeSync/1.0", "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    try:
        with opener.open(request, timeout=timeout) as response:
            body = response.read().decode("utf-8", errors="replace")
            return response.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(body)
        except Exception:
            return exc.code, {"error": body[:200]}


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Загрузка снимка базы FlipScope на Amvera")
    parser.add_argument("--server", default=os.environ.get("AMVERA_URL") or DEFAULT_SERVER)
    parser.add_argument("--file", type=Path, default=DEFAULT_FILE)
    parser.add_argument("--password", default=os.environ.get("AMVERA_ADMIN_PASSWORD") or os.environ.get("FLIPSCOPE_ADMIN_PASSWORD") or os.environ.get("ADMIN_PASSWORD") or "")
    parser.add_argument("--if-changed", action="store_true", help="Загружать только если файл изменился с прошлой загрузки")
    parser.add_argument("--quiet-if-same", action="store_true", help="Не писать в лог, если файл не изменился")
    parser.add_argument("--no-wait", action="store_true", help="Не ждать окончания пересчёта кэшей")
    args = parser.parse_args(argv)

    base = args.server.rstrip("/")
    src = args.file if args.file.is_absolute() else (ROOT / args.file)
    if not src.is_file():
        log(f"Не найден файл снимка: {src}")
        return 1
    raw = src.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    state: dict = {}
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if not isinstance(state, dict):
            state = {}
    except (OSError, json.JSONDecodeError):
        state = {}
    if args.if_changed and state.get("sha256") == sha and state.get("server") == base:
        if not args.quiet_if_same:
            log("Снимок не изменился с прошлой загрузки — пропускаем.")
        return 0
    if not args.password:
        log("Не задан пароль админки: добавь AMVERA_ADMIN_PASSWORD в .env или переменную окружения.")
        return 1

    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    status, data = request_json(opener, base + "/api/admin/login", {"password": args.password}, timeout=30)
    if status != 200:
        log(f"Вход в админку не удался: HTTP {status} {data.get('error') or ''}")
        return 1

    packed = gzip.compress(raw, compresslevel=6)
    log(f"Загружаем снимок: {src.stat().st_size / 1048576:.1f} МБ → {len(packed) / 1048576:.1f} МБ (gzip) на {base}")
    request = urllib.request.Request(
        base + "/api/admin/snapshot",
        data=packed,
        headers={"Content-Type": "application/json", "Content-Encoding": "gzip", "User-Agent": "FlipScopeSync/1.0"},
        method="POST",
    )
    started = time.time()
    try:
        with opener.open(request, timeout=240) as response:
            status = response.status
            data = json.loads(response.read().decode("utf-8", errors="replace") or "{}")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            data = json.loads(body)
        except Exception:
            data = {"error": body[:200]}
        status = exc.code
    except Exception as exc:  # noqa: BLE001
        log(f"Ошибка загрузки: {str(exc)[:200]}")
        return 1
    if status != 200:
        log(f"Сервер отклонил снимок: HTTP {status} {data.get('error') or ''}")
        return 1
    log(
        f"Снимок принят за {time.time() - started:.1f} с: лотов {data.get('total')}, новых {data.get('added')}, "
        f"обновлено {data.get('updated')}, кандидатов на алерты {data.get('candidates')}"
    )

    if not args.no_wait:
        for _ in range(45):
            time.sleep(3)
            st, overview = request_json(opener, base + "/api/admin/overview", timeout=30)
            if st != 200:
                continue
            update = ((overview.get("snapshot") or {}).get("update")) or {}
            if update and not update.get("warming"):
                log(f"Каталог и разбор обновлены за {update.get('duration')} с, алертов в канал: {update.get('alerts')}")
                break
        else:
            log("Пересчёт ещё идёт — сайт догрузит кэши сам.")

    try:
        STATE_FILE.write_text(
            json.dumps({"sha256": sha, "server": base, "uploaded_at": time.strftime("%Y-%m-%d %H:%M:%S"), "total": data.get("total")}, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
