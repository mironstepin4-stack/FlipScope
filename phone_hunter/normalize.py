from __future__ import annotations

import re
from dataclasses import dataclass

ALLOWED_STORAGE = {16, 32, 64, 128, 256, 512, 1024, 2048}

_STORAGE_RE = re.compile(r"(?<!\d)(\d{1,4})\s*(gb|гб|g\b|tb|тб|t\b)", re.IGNORECASE)


def _norm(text: str) -> str:
    return (
        (text or "")
        .lower()
        .replace("ё", "е")
        .replace("\u00a0", " ")
        .replace("\u2009", " ")
    )


@dataclass(frozen=True)
class PhoneConfig:
    brand: str
    model: str
    storage_gb: int

    @property
    def key(self) -> str:
        return self.label

    @property
    def label(self) -> str:
        storage = "1TB" if self.storage_gb == 1024 else f"{self.storage_gb}GB"
        return f"{self.brand} {self.model} {storage}"


@dataclass
class Flags:
    is_accessory: bool = False
    is_parts: bool = False
    is_fake: bool = False
    is_refurb: bool = False
    is_esim_only: bool = False
    is_new_sealed: bool = False
    has_box: bool = False
    prepay_text: bool = False
    offplatform_text: bool = False
    exchange_only: bool = False
    is_sold: bool = False
    price_bait: bool = False
    battery_pct: int | None = None


# --- Аксессуары / не телефоны -------------------------------------------------

_ACCESSORY_HEAD = re.compile(
    r"^\s*(?:чехол|чехлы|стекло|защитное стекло|пленка|бампер|накладка|кабель|"
    r"зарядка|зарядное|блок питания|адаптер|наушники|держатель|ремешок|"
    r"коробка от|аккумулятор для|дисплей для|экран для|модуль|камера для|"
    r"плата|шлейф|ремкомплект|запчасти?\s+для|инструмент для)\b"
)
_ACCESSORY_PHRASE = re.compile(
    r"\b(?:чехол|стекло|пленка|кабель|зарядка|зарядное устройство|блок питания|"
    r"адаптер|наушники|держатель|ремешок)\s+для\b"
)

# --- Дефекты / запчасти -------------------------------------------------------

_PARTS_PATTERNS = [
    r"на запчаст",
    r"под запчаст",
    r"под восстановлен",
    r"на восстановлен",
    r"не\s+работа\w*",
    r"перестал\w*\s+работ",
    r"(?<!не )(?<!без )(?:разбит|разбил|треснул|треснут)\w*",
    r"не включа",
    r"не заряжа",
    r"не держит заряд",
    r"акб\s+не\s+держит",
    r"аккумулятор\s+не\s+держит",
    r"(?:разбит|битый|треснут|трещин)\w*\s+(?:экран|дисплей|стекло|корпус|задн)",
    r"экран\s+(?:разбит|треснут|не работает|не показывает|битый|с полосами)",
    r"дисплей\s+(?:разбит|треснут|не работает|не показывает|битый)",
    r"нет изображения",
    r"полосы на экране",
    r"утоплен",
    r"после воды",
    r"кирпич",
    r"заблокирован\s*(?:icloud|айклауд|аккаунт|apple\s*id)",
    r"icloud\s*(?:заблок|лок|не снят)",
    r"не снят\s*(?:icloud|активац)",
    r"не читает\s*(?:sim|сим|imei)",
    r"нет сети",
    r"не ловит сеть",
    r"нужен ремонт",
    r"требует ремонта",
    r"неисправ",
    r"донор",
    r"не на ходу",
]

# --- Реф / замена деталей -----------------------------------------------------

_REFURB_PATTERNS = [
    r"\bреф\b",
    r"refurb",
    r"восстановленн",
    r"менян\w*\s+(?:экран|дисплей|корпус|стекло|задн\w+\s+крышк\w*)",
    r"(?:экран|дисплей|корпус|стекло)\s+менян",
    r"замен\w*\s+(?:экран|дисплей|корпус|стекло|задн\w+\s+крышк\w*)",
    r"(?:экран|дисплей|корпус|стекло)\s+замен\w*",
    r"новый\s+(?:экран|дисплей|корпус)",
    r"не оригинальн\w*\s+(?:экран|дисплей)",
    r"экран\s+(?:копия|аналог|не оригинал)",
    r"аналог\w*\s+экрана",
    r"переклеен",
    r"переклейк",
    r"полирован",
    r"полировк",
]

# --- Реплики / подделки -------------------------------------------------------

_FAKE_PATTERNS = [
    r"реплик",
    r"двойник",
    r"китайская копия",
    r"копия\s+(?:iphone|айфон|samsung|galaxy|телефона|смартфона)",
    r"под оригинал",
    r"1\s*:\s*1",
    r"1\s+в\s+1",
    r"(?:телефон|аппарат|iphone|айфон)\s+не\s+оригинал",
]

_ESIM_ONLY_PATTERNS = [
    r"только\s*(?:e-?sim|е-?сим)",
    r"e-?sim\s*only",
    r"only\s*e-?sim",
    r"без\s+(?:физической\s+)?(?:sim|сим)(?:\s*-?\s*лотка)?",
    r"нет\s+(?:sim|сим)-?\s*лотка",
    r"без\s+лотка\s+(?:sim|сим)",
]

_NEW_SEALED_PATTERNS = [
    r"запечатан",
    r"не активирован",
    r"новый\s+в\s+упаковке",
    r"новый\s+в\s+пленке",
    r"новый\s*,\s*в\s+упаковке",
]

_PREPAY_PATTERNS = [
    r"предоплат",
    r"залог",
    r"перевод\s+на\s+карту",
    r"оплат\w*\s+вперед",
    r"оплата\s+наперед",
    r"бронь\s+по",
    r"без\s+встречи",
    r"нет\s+возможности\s+встрет",
    r"не\s+могу\s+встрет",
]

# Объявления «только обмен»: низкая цена в карточке — не цена продажи, а приманка/условная.
# Важно не путать с «менялся только АКБ» и «продам или обменяю».
_EXCHANGE_ONLY_PATTERNS = [
    r"(?<!не\s)только\s+обмен",
    r"только\s+обменяю\b",
    r"только\s+меняю\b",
    r"\bменяю\s+только\b",
    r"только\s+на\s+обмен",
    r"выставил\w*\s+(?:телефон\s+)?(?:только\s+)?на\s+обмен",
    r"на\s+обмен\s+с\s+моей\s+доплат\w*",
    r"на\s+обмен\s+без\s+доплат\w*",
    r"обмен[^.!?]{0,25}не\s+продаж\w*",
    r"не\s+продаж\w*",
    r"без\s+продаж\w*",
    r"продаж\w*\s+не\s+(?:интересует|рассматрива\w*|нужна|планиру\w*)",
    r"не\s+интересует\s+продаж\w*",
    r"(?:он|телефон|аппарат)\s+не\s+продается",
    r"не\s+продается\s*[.!]?\s*(?:только\s+)?обмен",
    r"только\s+бартер",
    r"интересен\s+только\s+бартер",
    r"обмен[^.!?]{0,40}не\s+продаю",
]

# Если в тексте явно разрешена продажа — объявление НЕ «только обмен».
_POSITIVE_SALE_PATTERNS = [
    r"\bлибо\s+продам\b",
    r"\bили\s+продам\b",
    r"\bтакже\s+продам\b",
    r"\bпродам\s+за\b",
    r"\bпродаю\s+за\b",
    r"\bпродам\s+или\s+обмен",
    r"\bпродаю\s+или\s+обмен",
    r"\bпродам\s+либо\b",
    r"\bпродаю\s+либо\b",
    r"\bпродажа\s+возможна\b",
    r"\bвозможна\s+продажа\b",
]

# «Обмен» без слова «только»: «Обмен на айфон», «Обменяю на…», «Интересует обмен»,
# «Меняю на…» — если при этом нигде не сказано, что телефон продаётся.
_EXCHANGE_NEGATIVE_RE = re.compile(
    r"\b(?:без|баз)\s+[^.!?]{0,45}обмен\w*"
    r"|обмен\w*\s+не\s+(?:интересует|нужен|нужна|рассматрива\w*|требуется|возможен|предлагать|актуален)"
    r"|обмен\w*\s+(?:неинтересен|неактуален)"
    r"|не\s+(?:интересует|нужен|рассматрива\w*|предлагать)\s+обмен\w*"
    r"|\bне\s+обмен\w*"
    r"|обмен\w*[^.!?]{0,20}\bнет\w*"
    r"|\bнет\w*\s+[^.!?]{0,20}обмен\w*"
)
_EXCHANGE_INTENT_RE = re.compile(
    r"\bобмен\w*"
    r"|\bпоменяю\b"
    r"|\bпоменять\s+(?:на|айфон|iphone|телефон|смартфон|андроид|устройство|модель)\b"
    r"|\bменяю\s+(?:на|свой|свою|свое|телефон|айфон|iphone|смартфон|андроид|устройство|модель)\b"
)
_SALE_NEGATIVE_RE = re.compile(
    r"\bне\s+прода(?:ю|м|ет|ётся|ется|ём|ем|ёте|ете|ют|дут|вать|вал|ла|ли|но|ть)\w*"
    r"|\bпрода(?:жа|жи|жу|же|жей|ж)\b[^.!?]{0,25}\b(?:не\s+(?:интересует|рассматрива\w*|нужна|планиру\w*|будет|требуется)|нет)\b"
    r"|\b(?:без|не\s+для|не\s+на)\s+продаж\w*"
    r"|\bне\s+интересует\s+продаж\w*"
    r"|\bпродано\b|\bпродан(?:а|о|ы)?\b"
)
_SALE_POSITIVE_RE = re.compile(
    r"\bпрода(?:м|ю|ет|ётся|ется|ём|ем|ёте|ете|ют|дут|ть|вать|вал|ла|ли|жа|жи|жу|же|жей)\b"
    r"|\bв\s+продаже\b|\bк\s+продаже\b|\bна\s+продажу\b|\bпродаж\w*"
    r"|\bкуп(?:ить|лю|аю|ай|ите|ит|ка|ке|ку|ки)\b"
    r"|\bпокупк\w*|\bпокупа(?:ю|ете|ет|ем|й|йте)\b"
    r"|\bоплат\w*|\bрассрочк\w*|\bкредит\b"
    r"|\bторг\b(?!\s*(?:а|и)?\s*нет)"
    r"|\bвозможен\s+обмен\w*|\bобмен\w*\s+возможен\b|\bвозможность\s+обмен\w*"
    r"|\bесть\s+обмен\w*|\bобмен\w*\s+(?:тоже\s+)?есть\b"
    r"|\bобмен\w*\s+(?:приветству\w*|рассматрива\w*)|\bобмен\w*\s+(?:только\s+)?на\s+деньги\b"
    r"|\bрассмотр\w*[^.!?]{0,25}обмен\w*|\bобмен\w*[^.!?]{0,15}рассмотр\w*"
    r"|trade[\s-]?in|трейд[\s-]?ин|обменяй\w*|обменяем\s+ваш\w*|обмен\s+вашего"
    r"|\bмагазин\w*|\bскуп\w*|\bвыкуп\w*|\bкомиссион\w*|\bгарантия\b"
    r"|\bцен[аыу]\s*(?:[:—–-]|\s)\s*\d"
    r"|\bза\s+\d[\d\s]{2,}\s*(?:₽|руб)"
)


def _is_exchange_only(text: str) -> bool:
    if _any(_EXCHANGE_ONLY_PATTERNS, text) and not _any(_POSITIVE_SALE_PATTERNS, text):
        return True
    cleaned = _EXCHANGE_NEGATIVE_RE.sub(" ", text)
    if not _EXCHANGE_INTENT_RE.search(cleaned):
        return False
    sale_cleaned = _SALE_NEGATIVE_RE.sub(" ", text)
    return not _SALE_POSITIVE_RE.search(sale_cleaned)


# Уже продано / снято с продажи — в выборке продаж такому лоту не место.
_SOLD_PATTERNS = [
    r"(?<!не\s)\bпродано\b",
    r"(?<!не\s)\bпродан(?:а|о|ы)?\b",
    r"\bснято\s+с\s+продажи\b",
]

# Цена-приманка: в карточке стоит условная цена «для привлечения внимания»,
# а не реальная цена продажи. Фразы «мы не используем заниженные цены…» не считаем.
_PRICE_BAIT_PATTERNS = [
    r"(?:цена|цену)\s+(?:для|чисто\s+для)\s+(?:привлечени|привлечини|внимани)\w*",
    r"цен\w*\s+стоит\s+исключительно\s+для\s+внимани\w*",
    r"цен\w*\s+(?:символическ|условн)\w*",
    r"цен\w*\s+за\s+(?:1|одну|один)\s*(?:шт|штук|телефон|ед)\w*",
]

_OFFPLATFORM_RE = re.compile(r"whatsapp|ватсап|viber|вайбер|телеграм|telegram|\btg\b")
_BOX_RE = re.compile(r"коробк|полный комплект|\bкомплект\b|\bчек\b|зарядн|зарядка|кабель")

_BATTERY_RES = [
    re.compile(
        r"(?:акб|аккумулятор\w*|батаре\w*|емкост\w*|health|износ)[^\d%]{0,25}(\d{2,3})\s*%"
    ),
    re.compile(r"(\d{2,3})\s*%\s*(?:акб|аккумулятор\w*|батаре\w*|емкост\w*|health)"),
]


def _any(patterns: list[str], text: str) -> bool:
    return any(re.search(p, text) for p in patterns)


def extract_flags(title: str, description: str = "") -> Flags:
    title_norm = _norm(title)
    text = _norm(f"{title} {description}")

    flags = Flags()
    flags.is_accessory = bool(
        _ACCESSORY_HEAD.search(title_norm) or _ACCESSORY_PHRASE.search(title_norm)
    )
    flags.is_fake = _any(_FAKE_PATTERNS, text)
    flags.is_parts = _any(_PARTS_PATTERNS, text)
    flags.is_refurb = _any(_REFURB_PATTERNS, text)
    flags.is_esim_only = _any(_ESIM_ONLY_PATTERNS, text)
    flags.is_new_sealed = _any(_NEW_SEALED_PATTERNS, text)
    flags.has_box = bool(_BOX_RE.search(text))
    flags.prepay_text = _any(_PREPAY_PATTERNS, text)
    flags.offplatform_text = bool(_OFFPLATFORM_RE.search(text))
    flags.exchange_only = _is_exchange_only(text)
    flags.is_sold = _any(_SOLD_PATTERNS, text)
    flags.price_bait = _any(_PRICE_BAIT_PATTERNS, text)

    for rx in _BATTERY_RES:
        m = rx.search(text)
        if m:
            value = int(m.group(1))
            if 50 <= value <= 100:
                flags.battery_pct = value
            break

    return flags


# --- Модель и память ----------------------------------------------------------

_VARIANT_MAP = {
    "promax": "Pro Max",
    "pro": "Pro",
    "plus": "Plus",
    "mini": "Mini",
    "air": "Air",
}


def _parse_storage(text: str) -> int | None:
    for m in _STORAGE_RE.finditer(text):
        number = int(m.group(1))
        unit = m.group(2).lower()
        if unit in {"tb", "тб", "t"}:
            number *= 1024
        if number in ALLOWED_STORAGE:
            return number
    return None


def _parse_apple(text: str) -> tuple[str, str] | None:
    # iPhone 16e: буква e идёт вплотную к номеру и не должна путаться с «eSIM».
    me = re.search(r"(?:iphone|айфон)\s*(\d{1,2})e(?![a-z])", text)
    if me:
        return "Apple", f"iPhone {me.group(1)}e"
    if re.search(r"(?:iphone|айфон)\s*air\b", text):
        return "Apple", "iPhone Air"
    mx = re.search(r"(?:iphone|айфон)\s*(xr|xs\s*max|xs|x)(?![a-z0-9])", text)
    if mx:
        variant = {"xr": "XR", "xs": "XS", "xs max": "XS Max", "x": "X"}[re.sub(r"\s+", " ", mx.group(1))]
        return "Apple", f"iPhone {variant}"
    # iPhone 5c — отдельная модель, а не «iPhone 5».
    mc = re.search(r"(?:iphone|айфон)\s*([45])\s*c(?![a-z0-9])", text)
    if mc:
        return "Apple", f"iPhone {mc.group(1)}c"
    # iPhone 3GS
    mg = re.search(r"(?:iphone|айфон)\s*3\s*gs(?![a-z0-9])", text)
    if mg:
        return "Apple", "iPhone 3GS"
    ms = re.search(r"(?:iphone|айфон)\s*([456])\s*s(?![a-z0-9])(?:\s*(plus)(?![a-z]))?", text)
    if ms:
        return "Apple", f"iPhone {ms.group(1)}s" + (" Plus" if ms.group(2) else "")
    m = re.search(
        r"(?:iphone|айфон)\s*(\d{1,2})\s*(pro\s*max|promax|pro|plus|mini|air)?",
        text,
    )
    if not m:
        se = re.search(r"(?:iphone|айфон)\s*se(?:\s*(20\d{2}|[123])(?!\d))?(?![a-z])", text)
        if se:
            raw = se.group(1) or ""
            gen = {"2020": "2", "2022": "3", "2016": ""}.get(raw, raw)
            return "Apple", "iPhone SE" + (f" {gen}" if gen else "")
        return None
    number = m.group(1)
    variant_raw = (m.group(2) or "").replace(" ", "")
    variant = _VARIANT_MAP.get(variant_raw, "")
    model = f"iPhone {number}" + (f" {variant}" if variant else "")
    return "Apple", model


def _parse_samsung(text: str) -> tuple[str, str] | None:
    if not any(k in text for k in ("samsung", "galaxy", "самсунг", "галакси")):
        return None
    if re.search(r"(?:galaxy|галакси)\s*fold\b", text):
        return "Samsung", "Galaxy Fold"
    m = re.search(
        r"(?:galaxy|галакси)\s*(s\s*\d{1,2}|a\s*\d{1,2}|m\s*\d{1,2}|note\s*\d{1,2}|"
        r"z\s*fold\s*\d?|z\s*flip\s*\d?)(?:\s*(ultra|plus|fe|edge|\+))?",
        text,
    )
    if not m:
        m = re.search(
            r"(?:samsung|самсунг)\s+(s\s*\d{1,2}|a\s*\d{1,2}|m\s*\d{1,2}|note\s*\d{1,2})"
            r"(?:\s*(ultra|plus|fe|edge|\+))?",
            text,
        )
    if not m:
        return None

    series_raw = re.sub(r"\s+", "", m.group(1)).upper()
    variant_raw = (m.group(2) or "").lower()
    variant = {"fe": "FE", "edge": "Edge", "ultra": "Ultra", "plus": "Plus", "+": "Plus"}.get(variant_raw, variant_raw.capitalize())

    if series_raw.startswith("Z"):
        z = re.match(r"Z(FOLD|FLIP)(\d?)", series_raw)
        if z:
            series = f"Z {z.group(1).capitalize()}" + (f" {z.group(2)}" if z.group(2) else "")
        else:
            series = series_raw
    elif series_raw.startswith("NOTE"):
        series = "Note " + series_raw[4:]
    else:
        series = series_raw

    model = f"Galaxy {series}" + (f" {variant}" if variant else "")
    return "Samsung", model


def _parse_xiaomi(text: str) -> tuple[str, str] | None:
    if not any(k in text for k in ("xiaomi", "redmi", "poco", "сяоми", "редми", "поко")):
        return None
    m = re.search(
        r"(redmi(?:\s*note)?\s*\d{1,2}[a-z]?(?:\s*pro\+?(?:\s*plus)?|\s*plus|\s*ultra)?|"
        r"redmi\s*turbo\s*\d{1,2}(?:\s*pro)?|"
        r"poco\s*[a-z]?\d{1,2}[a-z]?(?:\s*pro\+?|\s*ultra)?|"
        r"xiaomi\s*(?:mi\s*)?\d{1,2}[a-z]?(?:\s*pro\+?|\s*ultra)?)",
        text,
    )
    if not m:
        return None
    raw = re.sub(r"\s+", " ", m.group(1)).strip()
    parts = []
    for part in raw.split():
        low = part.lower()
        if low == "xiaomi" and not parts:
            continue
        if low in {"pro", "plus", "ultra", "note", "max", "gt", "lite", "t", "c"}:
            parts.append(low.capitalize())
        elif re.match(r"^[a-z]\d", low) or re.match(r"^\d+[a-z]$", low):
            parts.append(low.upper())
        else:
            parts.append(low[:1].upper() + low[1:])
    model = " ".join(parts).strip()
    if not model:
        return None
    return "Xiaomi", model


def _cap(value: str) -> str:
    value = value.strip()
    if not value:
        return ""
    return value[:1].upper() + value[1:]


def _parse_vivo(text: str) -> tuple[str, str] | None:
    if not any(k in text for k in ("vivo", "виво")):
        return None
    mx = re.search(r"(?:vivo|виво)\s*(nex)\s*(\d{1,2})(?:\s*(pro|s|lite))?", text)
    if mx:
        variant = _cap(mx.group(3) or "")
        return "Vivo", f"Nex {mx.group(2)}" + (f" {variant}" if variant else "")
    mf = re.search(r"(?:vivo|виво)\s*x\s*fold\s*(\d{1,2})(?:\s*(pro|se))?", text)
    if mf:
        variant = _cap(mf.group(2) or "")
        return "Vivo", f"X Fold {mf.group(1)}" + (f" {variant}" if variant else "")
    m = re.search(
        r"(?:vivo|виво)\s*([a-z]\s*\d{1,3}[a-z]?)(?:\s*(pro\s*mini|pro\+?|pro|plus|lite|ultra|se|gt|mini))?",
        text,
    )
    if not m:
        return None
    series = re.sub(r"\s+", "", m.group(1)).upper()
    variant_raw = re.sub(r"\s+", " ", (m.group(2) or "")).strip().lower()
    variant = "Pro Mini" if variant_raw == "pro mini" else _cap(variant_raw)
    model = series + (f" {variant}" if variant else "")
    return "Vivo", model


def _parse_oppo(text: str) -> tuple[str, str] | None:
    if not any(k in text for k in ("oppo", "оппо")):
        return None
    mr = re.search(r"(?:oppo|оппо)\s*r\s*(\d{1,3}[a-z]?)(?:\s*(pro\+?|pro|plus|f))?", text)
    if mr:
        variant = _cap(mr.group(2) or "")
        return "OPPO", f"R{mr.group(1).upper()}" + (f" {variant}" if variant else "")
    m = re.search(
        r"(?:oppo|оппо)\s*(reno|a|f|find)\s*([a-z]?\d{1,3}[a-z]?)(?:\s*(pro\+?|pro|plus|ultra|lite))?",
        text,
    )
    if not m:
        return None
    line = m.group(1)
    number = m.group(2).upper()
    variant = _cap(m.group(3) or "")
    if line == "reno":
        model = f"Reno {number}"
    elif line == "find":
        model = f"Find {number}"
    else:
        model = f"{line.upper()}{number}"
    if variant:
        model += f" {variant}"
    return "OPPO", model


def _parse_oneplus(text: str) -> tuple[str, str] | None:
    if not any(k in text for k in ("oneplus", "one plus", "ванплас", "ван плюс")):
        return None
    if re.search(r"(?:oneplus|one\s*plus|ванплас|ван\s*плюс)\s*open\b", text):
        return "OnePlus", "Open"
    mace = re.search(
        r"(?:oneplus|one\s*plus|ванплас|ван\s*плюс)\s*ace\s*(\d{1,2}[a-z]?)(?:\s*(pro\+?|pro|plus|race|t))?",
        text,
    )
    if mace:
        variant = _cap(mace.group(2) or "")
        return "OnePlus", f"Ace {mace.group(1).upper()}" + (f" {variant}" if variant else "")
    m = re.search(
        r"(?:oneplus|one\s*plus|ванплас|ван\s*плюс)\s*(nord\s*(?:ce\s*)?\d{1,3}[a-z]?|n\d{1,3}[a-z]?|\d{1,3}[a-z]?)(?:\s*(pro\+?|pro|plus|ce|lite))?",
        text,
    )
    if not m:
        return None
    raw = re.sub(r"\s+", " ", m.group(1)).strip().upper()
    variant = _cap(m.group(2) or "")
    if raw.startswith("NORD"):
        model = f"Nord {raw[4:].strip()}"
    elif raw.startswith("N") and raw[1:2].isdigit():
        model = f"Nord {raw}"
    else:
        model = raw
    if variant:
        model += f" {variant}"
    return "OnePlus", model


def _parse_realme(text: str) -> tuple[str, str] | None:
    if not any(k in text for k in ("realme", "реалми")):
        return None
    m = re.search(
        r"(?:realme|реалми)\s*(note\s*)?(narzo\s*\d{1,3}[a-z]?|c\d{2,3}|gt\s*\d{1,2}[a-z]?|\d{1,3}[a-z]?)(?:\s*(pro\+?|pro|plus|ultra|max))?",
        text,
    )
    if not m:
        return None
    note_prefix = "Note " if m.group(1) else ""
    raw = re.sub(r"\s+", " ", m.group(2)).strip()
    if raw.lower().startswith("narzo"):
        series = f"Narzo {raw.split()[-1].upper()}"
    elif raw.lower().startswith("gt"):
        series = f"GT {raw[2:].strip().upper()}"
    elif raw.lower().startswith("c"):
        series = raw.upper()
    else:
        series = raw.upper()
    variant = _cap(m.group(3) or "")
    model = f"{note_prefix}{series}" + (f" {variant}" if variant else "")
    return "Realme", model


def _parse_honor(text: str) -> tuple[str, str] | None:
    if not any(k in text for k in ("honor", "хонор")):
        return None
    magic = re.search(
        r"(?:honor|хонор)\s*magic\s*(v\s*\d{1,2}|\d{1,2})(?:\s*(pro\+?|pro|vs|lite))?",
        text,
    )
    if magic:
        series = re.sub(r"\s+", "", magic.group(1)).upper()
        variant = _cap(magic.group(2) or "")
        model = f"Magic {series}" + (f" {variant}" if variant else "")
        return "Honor", model
    m = re.search(
        r"(?:honor|хонор)\s*([a-z]?\s*\d{1,3}[a-z]?)(?:\s*(pro\+?|pro|plus|lite|se|max))?",
        text,
    )
    if not m:
        return None
    series = re.sub(r"\s+", "", m.group(1)).upper()
    variant = _cap(m.group(2) or "")
    model = series + (f" {variant}" if variant else "")
    return "Honor", model


def _parse_google(text: str) -> tuple[str, str] | None:
    if not any(k in text for k in ("pixel", "пиксель")):
        return None
    fold = re.search(r"(?:google\s*)?(?:pixel|пиксель)\s*fold(?:\s*(pro))?", text)
    if fold:
        return "Google", "Pixel Fold" + (" Pro" if fold.group(1) else "")
    m = re.search(
        r"(?:google\s*)?(?:pixel|пиксель)\s*(\d{1,2}[a-z]?)(?:\s*(pro\s*xl|pro|xl|a))?",
        text,
    )
    if not m:
        return None
    series = m.group(1).upper()
    variant_raw = re.sub(r"\s+", " ", m.group(2) or "").strip().lower()
    variant = {"pro xl": "Pro XL", "pro": "Pro", "xl": "XL", "a": "A"}.get(variant_raw, _cap(variant_raw))
    model = f"Pixel {series}" + (f" {variant}" if variant else "")
    return "Google", model


def _parse_iqoo(text: str) -> tuple[str, str] | None:
    if "iqoo" not in text and "ику" not in text:
        return None
    m = re.search(
        r"(?:iqoo|ику)\s*(?:(z|neo|i|u|v|digit)\s*)?(\d{1,2}[a-z]?)(?:\s*(turbo|pro\+?|pro|plus|lite|se))?",
        text,
    )
    if not m:
        return None
    line = m.group(1)
    number = m.group(2).upper()
    variant = _cap(m.group(3) or "")
    if line and line.lower() in {"z", "i", "u", "v"}:
        model = f"{line.upper()}{number}"
    elif line:
        model = f"{_cap(line)} {number}"
    else:
        model = number
    if variant:
        model += f" {variant}"
    return "iQOO", model


def _parse_infinix(text: str) -> tuple[str, str] | None:
    if not any(k in text for k in ("infinix", "инфиникс")):
        return None
    m = re.search(
        r"(?:infinix|инфиникс)\s*(note|hot|gt|zero|smart)\s*-?\s*(\d{1,2}[a-z]?)(?:\s*(pro\+?|pro|i|lite|ultra|play))?",
        text,
    )
    if not m:
        return None
    model = f"{_cap(m.group(1))} {m.group(2).upper()}"
    variant = _cap(m.group(3) or "")
    if variant:
        model += f" {variant}"
    return "Infinix", model


def _parse_tecno(text: str) -> tuple[str, str] | None:
    if not any(k in text for k in ("tecno", "текно")):
        return None
    m = re.search(
        r"(?:tecno|текно)\s*(camon|spark|pova|phantom|pop)\s*(x|z|i|pro)?\s*(\d{1,2}[a-z]?)(?:\s*(pro\+?|pro|se|go|lite|ultra))?",
        text,
    )
    if not m:
        return None
    letter = (m.group(2) or "").upper()
    model = f"{_cap(m.group(1))} {letter}{m.group(3).upper()}"
    variant = _cap(m.group(4) or "")
    if variant:
        model += f" {variant}"
    return "Tecno", model


def _parse_motorola(text: str) -> tuple[str, str] | None:
    if not any(k in text for k in ("motorola", "моторола", "moto ")):
        return None
    m = re.search(
        r"(?:motorola|моторола|moto)\s*(?:(edge|razr)\s*)?(g|e)?\s*-?\s*(\d{1,3}[a-z]?)(?:\s*(pro|plus|ultra|neo|fusion|power|play))?",
        text,
    )
    if not m:
        return None
    line = (m.group(1) or "").lower()
    prefix = (m.group(2) or "").lower()
    number = m.group(3).upper()
    variant = _cap(m.group(4) or "")
    if line:
        model = f"{_cap(line)} {number}"
    else:
        model = f"Moto {prefix.upper()}{number}" if prefix else f"Moto {number}"
    if variant:
        model += f" {variant}"
    return "Motorola", model


def _parse_nothing(text: str) -> tuple[str, str] | None:
    if not any(k in text for k in ("nothing", "cmf")):
        return None
    m = re.search(r"(?:nothing\s*(?:phone)?|cmf\s*phone)\s*\(?\s*(\d[a-z]?)\s*\)?", text)
    if not m:
        return None
    return "Nothing", f"Phone {m.group(1).upper()}"


def _parse_huawei(text: str) -> tuple[str, str] | None:
    if not any(k in text for k in ("huawei", "хуавей")):
        return None
    m = re.search(
        r"(?:huawei|хуавей)\s*(pura|mate|nova|pocket|p)\s*([a-z]?\d{1,2}[a-z]?)(?:\s*(pro\+?|pro|ultra|max|se|lite))?",
        text,
    )
    if not m:
        return None
    line = m.group(1)
    series = m.group(2).upper()
    variant = _cap(m.group(3) or "")
    if line == "p":
        model = f"P{series}"
    else:
        model = f"{_cap(line)} {series}"
    if variant:
        model += f" {variant}"
    return "Huawei", model


def _title_model(raw: str) -> str:
    words: list[str] = []
    for part in re.sub(r"\s+", " ", raw).strip().split(" "):
        low = part.lower()
        if re.match(r"^[a-z]\d", low):
            words.append(low.upper())
        elif re.match(r"^\d", low) or "+" in low:
            words.append(low)
        else:
            words.append(_cap(low))
    return " ".join(words)


def _parse_sony(text: str) -> tuple[str, str] | None:
    if "xperia" not in text:
        return None
    m = re.search(
        r"xperia\s*(1|5|10|l\d|z\d|xz\d?|x\d?)(?![a-z0-9])\s*(?:mark\s*)?(?:(viii|vii|iii|iv|vi|ix|ii|v|x|i)(?![a-z0-9]))?(?:\s*(pro|plus|ultra|compact|premium))?",
        text,
    )
    if not m:
        return None
    series = m.group(1).upper()
    mark = (m.group(2) or "").upper()
    variant = _cap(m.group(3) or "")
    model = f"Xperia {series}" + (f" {mark}" if mark else "") + (f" {variant}" if variant else "")
    return "Sony", model


def _parse_redmagic(text: str) -> tuple[str, str] | None:
    if not any(k in text for k in ("redmagic", "red magic", "редмагик")):
        return None
    m = re.search(r"(?:red\s*magic|redmagic|редмагик)\s*(\d{1,2})(?:\s*(pro\+?|pro|plus|s|air|ultra))?", text)
    if not m:
        return None
    variant = _cap(m.group(2) or "")
    return "RedMagic", m.group(1) + (f" {variant}" if variant else "")


def _parse_blackshark(text: str) -> tuple[str, str] | None:
    if not any(k in text for k in ("black shark", "blackshark", "блэк шарк", "блэкшарк")):
        return None
    m = re.search(r"(?:black\s*shark|blackshark|блэк\s*шарк|блэкшарк)\s*(\d{1,2})(?:\s*(pro|s|plus|helo))?", text)
    if not m:
        return None
    variant = _cap(m.group(2) or "")
    return "Black Shark", m.group(1) + (f" {variant}" if variant else "")


def _parse_nubia(text: str) -> tuple[str, str] | None:
    if not any(k in text for k in ("nubia", "нубиа")):
        return None
    m = re.search(
        r"(?:nubia|нубиа)\s*(z\s*\d{2,3}|neo\s*\d{1,2}[a-z]?|flip\s*\d?)(?:\s*(ultra|pro\+?|pro|plus|s|air))?",
        text,
    )
    if not m:
        return None
    raw = re.sub(r"\s+", "", m.group(1)).upper()
    if raw.startswith("NEO"):
        series = f"Neo {raw[3:]}"
    elif raw.startswith("FLIP"):
        series = "Flip" + (f" {raw[4:]}" if raw[4:] else "")
    else:
        series = raw
    variant = _cap(m.group(2) or "")
    return "Nubia", series + (f" {variant}" if variant else "")


def _parse_meizu(text: str) -> tuple[str, str] | None:
    if not any(k in text for k in ("meizu", "мейзу")):
        return None
    m = re.search(
        r"(?:meizu|мейзу)\s*(note\s*\d{1,2}|\d{2,3}(?:\s*(?:pro|plus|infinity|ultra|note))?|mx\s*\d?)",
        text,
    )
    if not m:
        return None
    return "Meizu", _title_model(m.group(1))


def _parse_zte(text: str) -> tuple[str, str] | None:
    if not any(k in text for k in ("zte", "зте")):
        return None
    m = re.search(
        r"(?:zte|зте)\s*(axon\s*\d{1,2}(?:\s*(?:mini|ultra|pro|plus))?|blade\s*\d{1,3}(?:\s*(?:pro|plus|ultra))?|nubia\s*z\s*\d{2,3})",
        text,
    )
    if not m:
        return None
    return "ZTE", _title_model(m.group(1))


def _parse_asus(text: str) -> tuple[str, str] | None:
    if not any(k in text for k in ("asus", "rog", "zenfone", "асус")):
        return None
    m = re.search(r"(?:rog\s*phone|rog)\s*(\d{1,2})(?:\s*(pro|ultimate|plus))?", text)
    if m:
        variant = _cap(m.group(2) or "")
        return "Asus", f"ROG Phone {m.group(1)}" + (f" {variant}" if variant else "")
    m = re.search(r"zenfone\s*(\d{1,2})(?:\s*(pro|ultra))?", text)
    if m:
        variant = _cap(m.group(2) or "")
        return "Asus", f"Zenfone {m.group(1)}" + (f" {variant}" if variant else "")
    return None


def _parse_lg(text: str) -> tuple[str, str] | None:
    if not re.search(r"\blg\b|элджи", text):
        return None
    m = re.search(r"\blg\s*(v\s*\d{2,3}|g\s*\d{1,2}|q\s*\d{1,2}|velvet|wing)(?:\s*(thinq|thin\s*q|plus|pro))?", text)
    if not m:
        return None
    series = re.sub(r"\s+", "", m.group(1)).upper()
    variant = ""
    if m.group(2):
        raw = re.sub(r"\s+", "", m.group(2)).lower()
        variant = " ThinQ" if raw == "thinq" else f" {_cap(raw)}"
    return "LG", series + variant


def _parse_legion(text: str) -> tuple[str, str] | None:
    if not re.search(r"legion|легион", text):
        return None
    m = re.search(r"legion\s*(y\s*\d{2}|phone\s*\d|duel)(?:\s*(pro|ultimate))?", text)
    if not m:
        return None
    series = re.sub(r"\s+", "", m.group(1)).upper()
    if series.startswith("PHONE"):
        series = "Phone " + series[5:]
    variant = _cap(m.group(2) or "")
    return "Lenovo", f"Legion {series}" + (f" {variant}" if variant else "")


def _parse_brand_model(text: str) -> tuple[str, str] | None:
    return (
        _parse_apple(text)
        or _parse_samsung(text)
        or _parse_xiaomi(text)
        or _parse_iqoo(text)
        or _parse_vivo(text)
        or _parse_oppo(text)
        or _parse_oneplus(text)
        or _parse_realme(text)
        or _parse_honor(text)
        or _parse_google(text)
        or _parse_nothing(text)
        or _parse_huawei(text)
        or _parse_infinix(text)
        or _parse_tecno(text)
        or _parse_motorola(text)
        or _parse_redmagic(text)
        or _parse_blackshark(text)
        or _parse_sony(text)
        or _parse_asus(text)
        or _parse_meizu(text)
        or _parse_zte(text)
        or _parse_nubia(text)
        or _parse_lg(text)
        or _parse_legion(text)
    )


def parse_phone(title: str, description: str = "") -> PhoneConfig | None:
    """Достаёт бренд, модель и память. Заголовок важнее описания.

    В описаниях продавцы часто пишут «обмен на iPhone 16 Pro» или перечисляют
    другие телефоны — из-за этого объявление vivo X300 раньше превращалось
    в Apple iPhone 16 Pro. Поэтому сначала разбираем заголовок, а описание
    используем только как запасной вариант (и для памяти, если её нет в заголовке).
    """
    title_norm = _norm(title)
    full_norm = _norm(f"{title} {description}")
    storage = _parse_storage(title_norm) or _parse_storage(full_norm)
    if storage is None:
        return None

    parsed = _parse_brand_model(title_norm) or _parse_brand_model(full_norm)
    if parsed is None:
        return None
    brand, model = parsed
    return PhoneConfig(brand=brand, model=model, storage_gb=storage)
