from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
PROFILE_DIR = DATA_DIR / "avito-profile"
STATUS_FILE = DATA_DIR / "monitor_status.json"
QUERIES_FILE = DATA_DIR / "queries.txt"
DEFAULT_SERVER = "http://127.0.0.1:8765"
DEFAULT_QUERIES = [
    'iphone 11',
    'iphone 11 pro',
    'iphone 11 pro max',
    'iphone 12',
    'iphone 12 mini',
    'iphone 12 pro',
    'iphone 12 pro max',
    'iphone 13',
    'iphone 13 mini',
    'iphone 13 pro',
    'iphone 14',
    'iphone 14 plus',
    'iphone 14 pro',
    'iphone 14 pro max',
    'iphone se',
    'iphone 15',
    'iphone 15 plus',
    'iphone 15 pro',
    'iphone 15 pro max',
    'iphone 16',
    'iphone 16 plus',
    'iphone 16e',
    'iphone 16 pro',
    'iphone 16 pro max',
    'iphone 17',
    'iphone 17 pro',
    'iphone 17 pro max',
    'iphone air',
    'galaxy s20',
    'galaxy s21',
    'galaxy s21 ultra',
    'galaxy s22',
    'galaxy s22 ultra',
    'galaxy s23',
    'galaxy s23 plus',
    'galaxy s23 ultra',
    'galaxy s23 fe',
    'galaxy s24',
    'galaxy s24 plus',
    'galaxy s24 ultra',
    'galaxy s24 fe',
    'galaxy s25',
    'galaxy s25 plus',
    'galaxy s25 ultra',
    'galaxy s25 edge',
    'galaxy s26',
    'galaxy s26 plus',
    'galaxy s26 ultra',
    'galaxy a15',
    'galaxy a16',
    'galaxy a34',
    'galaxy a35',
    'galaxy a54',
    'galaxy a55',
    'galaxy a56',
    'galaxy note 20 ultra',
    'galaxy z flip 5',
    'galaxy z flip 6',
    'galaxy z fold 5',
    'galaxy z fold 6',
    'xiaomi 12',
    'xiaomi 12t',
    'xiaomi 13',
    'xiaomi 13t',
    'xiaomi 13 pro',
    'xiaomi 13 ultra',
    'xiaomi 14',
    'xiaomi 14t',
    'xiaomi 14 pro',
    'xiaomi 14 ultra',
    'xiaomi 15',
    'xiaomi 15t',
    'xiaomi 15 pro',
    'xiaomi 15 ultra',
    'redmi note 11',
    'redmi note 12',
    'redmi note 13',
    'redmi note 13 pro',
    'redmi note 14',
    'redmi note 14 pro',
    'redmi 13c',
    'redmi 14c',
    'poco f6',
    'poco f6 pro',
    'poco f7',
    'poco x5 pro',
    'poco x6',
    'poco x6 pro',
    'poco x7',
    'poco x7 pro',
    'vivo x90',
    'vivo x100',
    'vivo x100 pro',
    'vivo x100 ultra',
    'vivo x200',
    'vivo x200 pro',
    'vivo x200 pro mini',
    'vivo x300',
    'vivo x300 pro',
    'vivo v29',
    'vivo v30',
    'vivo v40',
    'vivo v50',
    'vivo v50 pro',
    'vivo t3',
    'vivo t4',
    'vivo y35',
    'oppo reno 10',
    'oppo reno 11',
    'oppo reno 12',
    'oppo reno 13',
    'oppo reno 13 pro',
    'oppo reno 14',
    'oppo a5 pro',
    'oppo a58',
    'oppo a78',
    'oppo a79',
    'oppo find x6 pro',
    'oppo find x7',
    'oppo find x8',
    'oppo find x8 pro',
    'oppo find x8 ultra',
    'oneplus 9 pro',
    'oneplus 10 pro',
    'oneplus 11',
    'oneplus 12',
    'oneplus 12r',
    'oneplus 13',
    'oneplus 13r',
    'oneplus open',
    'oneplus nord 3',
    'oneplus nord 4',
    'oneplus nord 5',
    'oneplus nord ce 4',
    'realme 11 pro',
    'realme 12 pro',
    'realme 13 pro+',
    'realme 14 pro+',
    'realme c65',
    'realme note 50',
    'realme gt',
    'realme gt 6',
    'realme gt 6t',
    'realme gt 7',
    'realme gt 7 pro',
    'honor 70',
    'honor 80',
    'honor 90',
    'honor 90 pro',
    'honor 200',
    'honor 200 pro',
    'honor 400 pro',
    'honor x8',
    'honor x9b',
    'honor x9c',
    'honor magic 5 pro',
    'honor magic 6',
    'honor magic 6 pro',
    'honor magic 7 pro',
    'honor magic v2',
    'pixel 6',
    'pixel 6a',
    'pixel 6 pro',
    'pixel 7',
    'pixel 7a',
    'pixel 7 pro',
    'pixel 8',
    'pixel 8a',
    'pixel 8 pro',
    'pixel 9',
    'pixel 9a',
    'pixel 9 pro',
    'pixel 9 pro xl',
    'pixel 10',
    'pixel 10 pro xl',
    'nothing phone 1',
    'nothing phone 2',
    'nothing phone 2a',
    'nothing phone 3',
    'nothing phone 3a',
    'huawei p60 pro',
    'huawei mate 60 pro',
    'huawei mate 50 pro',
    'huawei pura 70',
    'huawei pura 70 ultra',
    'huawei nova 12',
    'iphone xr',
    'iphone xs',
    'iphone xs max',
    'iphone x',
    'iphone 8',
    'iphone 8 plus',
    'iphone 7',
    'iphone 7 plus',
    'iphone 6s',
    'galaxy s10',
    'galaxy s10 plus',
    'galaxy s9',
    'galaxy note 10 plus',
    'galaxy a50',
    'galaxy a51',
    'galaxy a52',
    'galaxy a53',
    'galaxy a32',
    'galaxy a33',
    'galaxy a73',
    'galaxy a14',
    'galaxy a25',
    'galaxy a05',
    'galaxy a24',
    'xiaomi mi 10',
    'xiaomi mi 11',
    'xiaomi 11t',
    'redmi note 8 pro',
    'redmi note 9',
    'redmi note 10',
    'redmi note 10 pro',
    'redmi 9a',
    'redmi 9c',
    'redmi 10',
    'redmi 12',
    'redmi 12c',
    'poco x3',
    'poco x3 pro',
    'poco m3',
    'poco f3',
    'poco f5',
    'poco m6 pro',
    'vivo y11',
    'vivo y17',
    'vivo y21',
    'vivo y27',
    'vivo y31',
    'vivo y36',
    'vivo v21',
    'vivo v23',
    'vivo x60',
    'vivo x70',
    'vivo x80',
    'vivo x80 pro',
    'vivo v25',
    'vivo y02',
    'oppo a15',
    'oppo a16',
    'oppo a17',
    'oppo a18',
    'oppo a53',
    'oppo a54',
    'oppo a55',
    'oppo a57',
    'oppo a77',
    'oppo reno 5',
    'oppo reno 6',
    'oppo reno 7',
    'oppo reno 8',
    'oppo find x3 pro',
    'oppo find x5 pro',
    'oneplus 7 pro',
    'oneplus 8',
    'oneplus 8 pro',
    'oneplus 8t',
    'oneplus 9',
    'oneplus nord 2',
    'oneplus nord 2t',
    'oneplus nord ce 2',
    'realme 5 pro',
    'realme 6 pro',
    'realme 7 pro',
    'realme 8 pro',
    'realme 9 pro',
    'realme 10',
    'realme c35',
    'realme c55',
    'realme c53',
    'realme narzo 60',
    'realme narzo 70',
    'realme 9i',
    'honor 9x',
    'honor 10',
    'honor 20',
    'honor 30',
    'honor 50',
    'honor 30 pro',
    'honor x6',
    'honor x7',
    'honor x9',
    'honor 8x',
    'pixel 4',
    'pixel 4a',
    'pixel 4 xl',
    'pixel 5',
    'pixel 5a',
    'pixel 3 xl',
    'huawei p30',
    'huawei p30 pro',
    'huawei p40',
    'huawei p40 pro',
    'huawei p50',
    'huawei p50 pro',
    'huawei mate 20 pro',
    'huawei mate 30 pro',
    'huawei mate 40 pro',
    'huawei nova 9',
    'huawei nova 10',
    'infinix note 40',
    'infinix note 40 pro',
    'infinix hot 50',
    'infinix hot 50 pro',
    'infinix hot 40',
    'infinix gt 20 pro',
    'infinix zero 30',
    'infinix smart 8',
    'tecno camon 30',
    'tecno camon 30 pro',
    'tecno spark 20',
    'tecno spark 20 pro',
    'tecno pova 6 pro',
    'tecno pova 5',
    'tecno phantom x2',
    'motorola edge 50',
    'motorola edge 50 pro',
    'motorola edge 40',
    'motorola edge 40 neo',
    'motorola moto g84',
    'motorola moto g54',
    'motorola moto g85',
    'motorola razr 50',
    'motorola razr 40 ultra',
    'iqoo z9',
    'iqoo z9 turbo',
    'iqoo neo 10',
    'iqoo neo 9',
    'iqoo 13',
    'iqoo 12',
    'iqoo z7',
    'cmf phone 1',
]

CHROME_CANDIDATES = [
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
]

# Извлекает карточки б/у телефонов из выдачи Авито (все города).
# Возвращает {query, url, title, rows}; новые телефоны и аксессуары отбрасываются.
EXTRACT_JS = r"""
(q) => {
  const clean = (s) => (s || "").replace(/\s+/g, " ").trim();
  const NEW_COND = /^(новое|новый|новая|новые|запечатан)/i;
  const USED_COND = /^(б\/у|б\.у\.|бу\b|хорошее|отличное|среднее|плохое|требует ремонта|на запчасти|не работает|после ремонта|как новое)/i;
  const NEW_DESC = /(новое оригинальное устройство|новый в упаковке|запечатан|не активирован|заводск[а-я]* упаковк|новый телефон.{0,20}упаковк)/i;
  const rows = Array.from(document.querySelectorAll('[data-marker="item"]')).map((el) => {
    const a = el.querySelector('a[itemprop="url"], a[href]');
    const nameEl = el.querySelector('[itemprop="name"]');
    const title = clean(nameEl && nameEl.textContent);
    const priceMeta = el.querySelector('meta[itemprop="price"]');
    const price = Number((priceMeta && priceMeta.content) || 0);
    const ratingMeta = el.querySelector('meta[itemprop="ratingValue"]');
    const ratingRaw = ratingMeta && ratingMeta.content;
    const rating = ratingRaw != null && ratingRaw !== "" ? Number(String(ratingRaw).replace(",", ".")) : undefined;
    const lines = el.innerText.split(/\n+/).map(clean).filter(Boolean);
    const condIdx = lines.findIndex((line) => NEW_COND.test(line) || USED_COND.test(line) || /,\s*\d+([.,]\d+)?\s*(?:\u2033|"|\u0434\u044e\u0439\u043c)/.test(line));
    const condition = condIdx >= 0 ? lines[condIdx].split(",")[0].trim() : "";
    let cityLine = condIdx >= 0 && lines[condIdx + 1] ? lines[condIdx + 1] : "";
    if (!cityLine || /\u20bd|\u043e\u0442\u0437\u044b\u0432|\u0433\u0430\u0440\u0430\u043d\u0442/i.test(cityLine)) cityLine = "";
    let city = cityLine ? cityLine.split(",").pop().trim() : "";
    city = city.replace(/^(?:г\.\s*о\.|г\.|г\s+)/i, "").trim();
    const ps = Array.from(el.querySelectorAll("p"))
      .map((p) => clean(p.textContent))
      .filter((t) => t && t !== title && !/\u20bd/.test(t));
    ps.sort((x, y) => y.length - x.length);
    const description = ps.length ? ps[0] : "";
    const reviewsMatch = el.innerText.match(/(\d[\d\s\u00a0]*)\s*\u043e\u0442\u0437\u044b\u0432/i);
    const reviews = reviewsMatch ? Number(reviewsMatch[1].replace(/\D/g, "")) : undefined;
    const href = (a && a.href) || "";
    const idMatch = href.match(/_(\d+)(?:\?|$)/) || href.match(/-(\d+)(?:\?|$)/);
    if (!title || /^(чехол|стекло|пленка|зарядн|кабель|наушник|адаптер|коробка от)/i.test(title)) return null;
    if (NEW_COND.test(condition) || NEW_DESC.test(description) || NEW_DESC.test(title)) return null;
    const photos = [];
    for (const node of el.querySelectorAll('[data-marker^="slider-image/image-"]')) {
      if (photos.length >= 4) break;
      const raw = (node.getAttribute("data-marker") || "").replace("slider-image/image-", "").trim();
      if (/^https:\/\/[a-z0-9.-]+\.img\.avito\.st\//i.test(raw) && !photos.includes(raw)) photos.push(raw);
    }
    return {
      id: idMatch ? idMatch[1] : null,
      title,
      price,
      description: description.slice(0, 500),
      url: href.split("?")[0],
      seller_rating: Number.isFinite(rating) ? rating : undefined,
      seller_reviews: reviews,
      condition: condition || undefined,
      city: city || "\u0420\u043e\u0441\u0441\u0438\u044f",
      photo: photos[0] || undefined,
      photos,
    };
  }).filter((x) => x && x.id && x.title && x.price > 0);
  return { query: q, url: location.href, title: document.title, rows };
}
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def log(message: str) -> None:
    line = f"[{datetime.now().strftime('%H:%M:%S')}] {message}"
    print(line, flush=True)
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with (DATA_DIR / "monitor.log").open("a", encoding="utf-8") as handle:
            handle.write(f"{now_iso()} {message}\n")
    except OSError:
        pass


def write_status(**values) -> None:
    status = {}
    try:
        if STATUS_FILE.exists():
            status = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        status = {}
    status.update(values)
    status["pid"] = os.getpid()
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = STATUS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(status, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(STATUS_FILE)
    except OSError:
        pass


def load_queries() -> list[str]:
    if QUERIES_FILE.exists():
        lines = [
            line.strip()
            for line in QUERIES_FILE.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        if lines:
            return lines
    return list(DEFAULT_QUERIES)


def find_chrome(explicit: str | None = None) -> str:
    if explicit:
        if Path(explicit).exists():
            return explicit
        raise SystemExit(f"Chrome не найден: {explicit}")
    env_path = os.environ.get("CHROME_PATH")
    candidates = ([Path(env_path)] if env_path else []) + CHROME_CANDIDATES
    for path in candidates:
        if path and path.exists():
            return str(path)
    raise SystemExit("Не удалось найти chrome.exe. Укажи --chrome-path")


def chrome_source_profile() -> Path:
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    candidates = [
        local / "Google/Chrome/User Data",
        local / "Chromium/User Data",
    ]
    for path in candidates:
        if (path / "Default").is_dir():
            return path
    raise SystemExit("Не найден профиль Chrome в LOCALAPPDATA")


def copy_profile(source: Path, dest: Path) -> None:
    """Копирует рабочую сессию Chrome (cookies + localStorage) в отдельный профиль."""
    default_src = source / "Default"
    cookies = default_src / "Network" / "Cookies"
    if not cookies.exists():
        raise SystemExit(f"В профиле Chrome нет Cookies: {cookies}")

    if dest.exists():
        shutil.rmtree(dest)
    (dest / "Default" / "Network").mkdir(parents=True, exist_ok=True)

    files = [
        source / "Local State" ,
        default_src / "Preferences",
        default_src / "Secure Preferences",
        default_src / "Network" / "Cookies",
        default_src / "Network" / "Cookies-journal",
        default_src / "Network" / "Device Bound Sessions",
        default_src / "Network" / "Network Persistent State",
        default_src / "Network" / "NetworkDataMigrated",
        default_src / "Network" / "TransportSecurity",
        default_src / "Network" / "Trust Tokens",
        default_src / "Network" / "Reporting and NEL",
    ]
    copied = []
    for src_file in files:
        if not src_file.exists():
            continue
        relative = src_file.relative_to(source)
        dst_file = dest / relative
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(src_file, dst_file)
            copied.append(str(relative))
        except PermissionError as exc:
            raise SystemExit(
                "Файл профиля занят Chrome. Полностью закрой все окна Chrome "
                f"(и проверь трей) и повтори копирование.\n{src_file}: {exc}"
            ) from exc

    for folder in ("Local Storage", "Session Storage"):
        src_dir = default_src / folder
        if src_dir.is_dir():
            try:
                shutil.copytree(src_dir, dest / "Default" / folder, dirs_exist_ok=True)
                copied.append(f"Default/{folder}/")
            except PermissionError as exc:
                raise SystemExit(
                    "Папка профиля занята Chrome. Закрой все окна Chrome и повтори.\n"
                    f"{src_dir}: {exc}"
                ) from exc

    if not (dest / "Default" / "Network" / "Cookies").exists():
        raise SystemExit("Cookies не скопировались. Убедись, что Chrome полностью закрыт, и повтори.")

    log(f"Профиль Chrome скопирован в {dest} ({len(copied)} элементов).")
    print("Готово. Теперь можно запускать: .\\.venv\\Scripts\\python.exe monitor.py --once")


_ADMIN_OPENER = None
_ADMIN_SERVER = ""
_ADMIN_PASSWORD = ""


def _load_env_file() -> None:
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


def admin_login(server: str, password: str) -> None:
    """Вход владельца на удалённом сервере (Amvera) — cookie остаётся в opener."""
    global _ADMIN_OPENER, _ADMIN_SERVER, _ADMIN_PASSWORD
    base = server.rstrip("/")
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    request = urllib.request.Request(
        base + "/api/admin/login",
        data=json.dumps({"password": password}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with opener.open(request, timeout=20) as response:
        data = json.loads(response.read().decode("utf-8"))
    if not data.get("ok"):
        raise RuntimeError(data.get("error") or "вход владельца не удался")
    _ADMIN_OPENER, _ADMIN_SERVER, _ADMIN_PASSWORD = opener, base, password


def post_json(url: str, payload: dict, timeout: float = 30.0) -> dict:
    global _ADMIN_OPENER
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    use_admin = _ADMIN_OPENER is not None and url.startswith(_ADMIN_SERVER)
    opener = _ADMIN_OPENER if use_admin else urllib.request.build_opener()
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with opener.open(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        # Сессия владельца истекла — входим заново и повторяем запрос.
        if exc.code == 401 and use_admin and _ADMIN_PASSWORD:
            admin_login(_ADMIN_SERVER, _ADMIN_PASSWORD)
            retry = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
            with _ADMIN_OPENER.open(retry, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        raise


def server_alive(server: str) -> bool:
    try:
        with urllib.request.urlopen(server.rstrip("/") + "/api/health", timeout=5) as response:
            return response.status == 200
    except (urllib.error.URLError, OSError):
        return False


def is_blocked_page(title: str, rows: list[dict]) -> bool:
    low = (title or "").lower()
    if not rows and ("доступ ограничен" in low or "проверка безопасности" in low or "проверка браузера" in low):
        return True
    return False


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="FlipScope — автоматический монитор Авито")
    parser.add_argument("--server", default=os.environ.get("FLIPSCOPE_URL", DEFAULT_SERVER))
    parser.add_argument("--admin-password", default=None, help="Пароль владельца для удалённого сервера (Amvera); по умолчанию из .env / FLIPSCOPE_ADMIN_PASSWORD")
    parser.add_argument("--profile", type=Path, default=PROFILE_DIR, help="Отдельный профиль Chrome для сбора")
    parser.add_argument("--chrome-path", default=None)
    parser.add_argument("--interval", type=int, default=180, help="Пауза между пачками запросов, секунд")
    parser.add_argument("--batch-size", type=int, default=3, help="Сколько запросов опрашивать за одну пачку (по умолчанию 3)")
    parser.add_argument("--once", action="store_true", help="Один прогон по всем запросам и выход")
    parser.add_argument("--headless", action="store_true", help="Запускать Chrome без окна (может блокироваться Авито)")
    parser.add_argument("--copy-profile", action="store_true", help="Скопировать рабочий профиль Chrome в data/avito-profile")
    parser.add_argument("--copy-profile-only", action="store_true", help="Только скопировать профиль и выйти")
    parser.add_argument("--source-profile", type=Path, default=None, help="Путь к User Data Chrome (по умолчанию LOCALAPPDATA)")
    parser.add_argument("--max-iterations", type=int, default=0, help="Ограничить число итераций (0 = без лимита)")
    args = parser.parse_args(argv)

    _load_env_file()
    target = args.server.rstrip("/")
    is_local = ("127.0.0.1" in target) or ("localhost" in target) or ("0.0.0.0" in target)
    if not is_local:
        password = args.admin_password or os.environ.get("FLIPSCOPE_ADMIN_PASSWORD") or os.environ.get("AMVERA_ADMIN_PASSWORD") or os.environ.get("ADMIN_PASSWORD") or ""
        if not password:
            print("Для удалённого сервера нужен пароль владельца: --admin-password или ADMIN_PASSWORD в .env")
            return 1
        try:
            admin_login(target, password)
        except Exception as exc:  # noqa: BLE001
            print(f"Не удалось войти в админку {target}: {exc}")
            return 1
        print(f"Монитор работает с удалённым сервером {target} (вход владельца выполнен)")

    if args.copy_profile or args.copy_profile_only:
        source = args.source_profile or chrome_source_profile()
        copy_profile(source, args.profile)
        if args.copy_profile_only:
            return 0

    if not args.profile.exists():
        print(
            "Профиль для сбора не найден: " + str(args.profile) + "\n"
            "Сделай один раз:\n"
            "  1. Полностью закрой все окна Chrome.\n"
            "  2. .\\.venv\\Scripts\\python.exe monitor.py --copy-profile-only\n"
            "  3. .\\.venv\\Scripts\\python.exe monitor.py --once\n"
            "Если Chrome ещё открыт, копирование завершится понятной ошибкой."
        )
        return 1

    if not server_alive(args.server):
        print(f"Сервер {args.server} не отвечает. Сначала запусти run.bat (или server.py).")
        return 1

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Не установлен playwright. Выполни: .\\.venv\\Scripts\\python.exe -m pip install playwright")
        return 1

    chrome_path = find_chrome(args.chrome_path)
    queries = load_queries()
    log(
        f"Монитор запущен: {len(queries)} запросов, пачка {max(1, args.batch_size)} раз в {args.interval} с, профиль {args.profile}"
    )

    try:
        state = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
        index = int(state.get("query_index", -1)) + 1
    except (OSError, json.JSONDecodeError, ValueError):
        index = 0

    write_status(started_at=now_iso(), last_error=None)
    processed = 0

    try:
        with sync_playwright() as playwright:
            context = playwright.chromium.launch_persistent_context(
                str(args.profile),
                executable_path=chrome_path,
                headless=args.headless,
                viewport={"width": 1366, "height": 900},
                locale="ru-RU",
                timezone_id="Europe/Moscow",
                args=["--no-first-run", "--no-default-browser-check"],
            )
            page = context.pages[0] if context.pages else context.new_page()
            round_size = len(queries) if args.once else max(1, args.batch_size)
            while True:
                for step in range(round_size):
                    if args.max_iterations and processed >= args.max_iterations:
                        break
                    if args.once and processed >= len(queries):
                        break
                    query = queries[index % len(queries)]
                    index += 1
                    started = time.time()
                    try:
                        # Сортировка «сначала дешёвые»: наверх выходят б/у и недооценённые лоты, а не новые из магазинов.
                        url = "https://www.avito.ru/all/telefony?q=" + urllib.parse.quote(query) + "&s=1"
                        page.goto(url, wait_until="domcontentloaded", timeout=35000)
                        try:
                            page.wait_for_selector('[data-marker="item"]', timeout=25000)
                        except Exception:
                            pass
                        page.wait_for_timeout(900)
                        data = page.evaluate(EXTRACT_JS, query)
                        rows = data.get("rows") or []
                        title = data.get("title") or ""
                        if is_blocked_page(title, rows):
                            raise RuntimeError("Авито показал проверку безопасности/блокировку. Нужна пауза или обновление сессии профиля.")
                        if not rows:
                            raise RuntimeError("На странице не найдено карточек объявлений (возможно, изменилась разметка или выдана капча).")
                        endpoint = args.server.rstrip("/") + ("/api/ingest-avito" if is_local else "/api/admin/ingest")
                        response = post_json(endpoint, {"query": query, "listings": rows})
                        alerts = response.get("alerts") or []
                        elapsed = round(time.time() - started, 1)
                        log(
                            f"«{query}»: получено {len(rows)}, новых {response.get('added', 0)}, "
                            f"изменено {response.get('updated', 0)}, всего в базе {response.get('total', 0)}, "
                            f"алертов {len(alerts)}, {elapsed} с"
                        )
                        for alert in alerts:
                            log(
                                f"  АЛЕРТ {alert.get('kind')} {alert.get('id')} {alert.get('price')} ₽ "
                                f"telegram={alert.get('telegram', {}).get('status')}"
                            )
                        processed += 1
                        write_status(
                            last_run_at=now_iso(),
                            last_query=query,
                            last_ok_at=now_iso(),
                            last_error=None,
                            last_rows=len(rows),
                            last_added=response.get("added", 0),
                            last_updated=response.get("updated", 0),
                            last_total=response.get("total", 0),
                            last_alerts=len(alerts),
                            query_index=index,
                        )
                    except Exception as exc:
                        processed += 1
                        message = str(exc).strip().splitlines()[0][:300]
                        log(f"Ошибка по «{query}»: {message}")
                        try:
                            page.screenshot(path=str(DATA_DIR / "monitor_error.png"))
                        except Exception:
                            pass
                        write_status(last_run_at=now_iso(), last_query=query, last_error=message, query_index=index)

                    if args.max_iterations and processed >= args.max_iterations:
                        break
                    if args.once and processed >= len(queries):
                        break
                    if step < round_size - 1:
                        time.sleep(4)

                if args.once:
                    break
                if args.max_iterations and processed >= args.max_iterations:
                    break
                next_at = datetime.fromtimestamp(time.time() + max(30, args.interval), timezone.utc).isoformat(timespec="seconds")
                write_status(next_run_at=next_at)
                time.sleep(max(30, args.interval))
            context.close()
    except KeyboardInterrupt:
        log("Монитор остановлен пользователем (Ctrl+C).")
    except Exception as exc:
        log(f"Критическая ошибка монитора: {exc}")
        write_status(last_error=str(exc)[:300])
        return 1

    log("Монитор завершил работу.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
