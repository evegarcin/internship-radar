"""Small text / URL / ranking helpers shared across the backend."""
from __future__ import annotations

import hashlib
import html
import json
import re
import unicodedata
from datetime import date, datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

PROVINCE_ABBR = {
    "ontario": "ON",
    "quebec": "QC",
    "québec": "QC",
    "british columbia": "BC",
    "alberta": "AB",
    "nova scotia": "NS",
    "manitoba": "MB",
    "saskatchewan": "SK",
    "new brunswick": "NB",
    "newfoundland and labrador": "NL",
    "prince edward island": "PE",
    "yukon": "YT",
    "northwest territories": "NT",
    "nunavut": "NU",
}

CITY_PROVINCE = {
    "toronto": "ON", "ottawa": "ON", "mississauga": "ON", "brampton": "ON",
    "hamilton": "ON", "london": "ON", "markham": "ON", "vaughan": "ON",
    "kitchener": "ON", "waterloo": "ON", "windsor": "ON", "oshawa": "ON",
    "barrie": "ON", "guelph": "ON", "kingston": "ON", "sudbury": "ON",
    "thunder bay": "ON", "north york": "ON", "scarborough": "ON",
    "richmond hill": "ON", "oakville": "ON", "burlington": "ON",
    "greater sudbury": "ON", "kanata": "ON", "belle river": "ON",
    "sault ste. marie": "ON", "chatham": "ON", "chatham-kent": "ON",
    "woodstock": "ON", "whitby": "ON", "pickering": "ON", "oakville": "ON",
    "montreal": "QC", "montréal": "QC", "québec": "QC", "quebec city": "QC",
    "québec city": "QC", "laval": "QC", "gatineau": "QC", "sherbrooke": "QC",
    "brossard": "QC", "longueuil": "QC", "drummondville": "QC",
    "trois-rivières": "QC", "saint-laurent": "QC", "pointe-claire": "QC",
    "vancouver": "BC", "victoria": "BC", "burnaby": "BC", "richmond": "BC",
    "surrey": "BC", "kelowna": "BC", "abbotsford": "BC", "kamloops": "BC",
    "calgary": "AB", "edmonton": "AB", "red deer": "AB", "lethbridge": "AB",
    "fort mcmurray": "AB", "airdrie": "AB", "saskatoon": "SK", "regina": "SK",
    "winnipeg": "MB", "halifax": "NS", "dartmouth": "NS", "bedford": "NS",
    "sydney": "NS", "truro": "NS", "wolfville": "NS", "fredericton": "NB",
    "moncton": "NB", "saint john": "NB", "st. john's": "NL",
    "charlottetown": "PE", "whitehorse": "YT", "yellowknife": "NT",
    "iqaluit": "NU", "bedford": "NS",
}

PROVINCE_SET = set(PROVINCE_ABBR.values())

GENERIC_CITY_PROVINCE = {
    # Canada-wide / ambiguous — don't invent a province.
    "canada": "", "remote": "", "remote in canada": "", "remote (canada)": "",
    "ontario": "ON", "quebec": "QC", "british columbia": "BC", "alberta": "AB",
    "nova scotia": "NS", "manitoba": "MB", "saskatchewan": "SK",
    "new brunswick": "NB",
}

TRACKING_PARAMS = {
    "ref", "source", "gh_src", "utm_source", "utm_medium", "utm_campaign",
    "utm_content", "utm_term", "lever-source", "lever-origin", "src",
}


def clean_ws(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "").replace("\xa0", " ")).strip()


def strip_accents(value: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", value or "") if not unicodedata.combining(c)
    )


def canonical_url(url: str) -> str:
    """A dedupe-friendly URL key. Two trackers linking the same ATS job should match."""
    raw = html.unescape((url or "").strip())
    if not raw:
        return ""
    try:
        p = urlparse(raw)
        host = p.netloc.lower()
        if host.startswith("www."):
            host = host[4:]
        path = re.sub(r"/{2,}", "/", p.path).rstrip("/") or ""
        query = parse_qsl(p.query, keep_blank_values=True)
        qmap = {k.lower(): v for k, v in query}

        # Greenhouse jobs appear behind many branded URLs; the numeric id is canonical.
        if "gh_jid" in qmap and qmap["gh_jid"]:
            return f"greenhouse:{qmap['gh_jid']}"
        if "greenhouse.io" in host:
            if "embed/job_app" in path and qmap.get("token"):
                return f"greenhouse:{qmap['token']}"
            m = re.search(r"/jobs/(\d+)", path)
            if m:
                return f"greenhouse:{m.group(1)}"

        # SmartRecruiters: /Company/744000167...-slug
        if host == "jobs.smartrecruiters.com":
            m = re.match(r"/([^/]+)/(\d+)", path)
            if m:
                return f"smartrecruiters:{m.group(1).lower()}:{m.group(2)}"

        # LinkedIn: /jobs/view/slug-4488546454?tracking... -> linkedin:4488546454
        if "linkedin.com" in host and "/jobs/view" in path:
            m = re.search(r"/jobs/view/(?:[^/]*?-)?(\d{6,})", path) or re.search(r"(\d{9,})", path)
            if m:
                return f"linkedin:{m.group(1)}"

        # Workable: apply.workable.com/j/CODE  or  /account/j/CODE
        if "workable.com" in host:
            m = re.search(r"/j/([A-Z0-9]+)", path, re.I)
            if m:
                return f"workable:{m.group(1).upper()}"

        # Lever: /org/uuid/apply -> /org/uuid
        if host == "jobs.lever.co":
            path = re.sub(r"/apply$", "", path)

        # Ashby: /org/uuid/application -> /org/uuid
        if host == "jobs.ashbyhq.com":
            path = re.sub(r"/application$", "", path)

        if "myworkdayjobs.com" in host:
            # Workday URLs are case-insensitive; drop locale prefixes and tracking.
            path = re.sub(r"^/(en-US|en-CA|fr-CA|fr|en|en-GB)/", "/", path, flags=re.I)
            path = path.lower().rstrip("/")
            return urlunparse(("https", host, path, "", "", ""))

        kept = sorted(
            (k, v)
            for k, v in query
            if k.lower() not in TRACKING_PARAMS and not k.lower().startswith("utm_")
        )
        return urlunparse(("https", host, path, "", urlencode(kept), ""))
    except Exception:
        return raw


def make_job_id(url: str, source: str = "", source_id: str = "") -> str:
    key = canonical_url(url)
    if not key:
        key = f"{source}:{source_id}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def content_hash(payload) -> str:
    return hashlib.sha1(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    ).hexdigest()[:20]


def _title_city(city: str) -> str:
    city = clean_ws(city)
    if not city:
        return ""
    if city.isupper() or len(city) <= 3 or city.islower():
        words = []
        for raw_word in city.split(" "):
            bits = []
            for part in raw_word.split("-"):
                low = part.lower()
                if low in {"sur", "de", "du", "des", "la", "le", "les", "aux"} and bits:
                    bits.append(low)
                else:
                    bits.append("'".join(p.capitalize() for p in low.split("'")))
            words.append("-".join(bits))
        city = " ".join(words)
    return city


def normalize_location(raw: str | None, fallback: str = "") -> tuple[str, str]:
    """Return (display_location, province_abbr). Best-effort cleanup for tracker noise."""
    s = clean_ws(html.unescape(raw or ""))
    if not s:
        s = clean_ws(fallback)
    if ";" in s:
        s = s.split(";", 1)[0].strip()
    s = re.sub(r"\s*\((hybrid|remote|on-?site)\)\s*", " ", s, flags=re.I).strip(" ,;-")
    if s.lower() in {"canada", "canada remote", "canada hybrid", "remote in canada", "remote — canada", "remote - canada"}:
        return ("Remote — Canada" if "remote" in s.lower() else "Canada"), ""
    if not s:
        return "Canada", ""
    if s.lower().startswith("canada, "):
        s = s[8:].strip()

    # Some trackers use "ADDRESS:TORONTO" for Workday address lines.
    if ":" in s:
        left, right = s.rsplit(":", 1)
        if right.strip() and (len(right.strip()) < 35):
            s = right.strip()

    # Address string with a trailing ", ON A1A 1A1, Canada" — keep city + province.
    m = re.search(
        r"([A-Za-zÀ-ÿ.'\-]+(?:\s+[A-Za-zÀ-ÿ.'\-]+){0,3})\s*,\s*(ON|BC|QC|AB|NS|MB|SK|NB|NL|PE|YT|NT|NU)\b(?:\s+[A-Z]\d[A-Z]\s*\d[A-Z]\d)?",
        s,
    )
    if m and len(s) > 28:
        # Prefer a known city found inside the captured prefix (addresses start with a street).
        prefix = m.group(1)
        low_prefix = strip_accents(prefix).lower()
        chosen_city = None
        for city in sorted(CITY_PROVINCE, key=len, reverse=True):
            if re.search(rf"\b{re.escape(strip_accents(city))}\b", low_prefix):
                chosen_city = city
                break
        if chosen_city:
            s = f"{_title_city(chosen_city)}, {m.group(2)}"
        elif len(prefix.split()) <= 3:
            s = f"{_title_city(prefix)}, {m.group(2)}"
        else:
            s = f"{_title_city(prefix.split()[-1])}, {m.group(2)}"

    s = re.sub(r",?\s*Canada\s*$", "", s, flags=re.I).strip(" ,")
    s = re.sub(r",?\s*United States\s*$", "", s, flags=re.I).strip(" ,")
    s = re.sub(r",\s*(?:CA|USA?)$", "", s, flags=re.I).strip(" ,")
    if not s:
        return "Canada", ""

    # Replace full province names after a city ("Toronto, Ontario" -> "Toronto, ON").
    parts = [p.strip() for p in s.split(",") if p.strip()]
    if len(parts) >= 2:
        # Find a province part even when a postal code follows it.
        prov_idx = next(
            (i for i, p in enumerate(parts) if i >= 1 and (p.lower() in PROVINCE_ABBR or p.upper() in PROVINCE_SET)),
            None,
        )
        if prov_idx is not None:
            raw_prov = parts[prov_idx]
            prov = PROVINCE_ABBR.get(raw_prov.lower(), raw_prov.upper())
            city = _title_city(parts[0])
            s = f"{city}, {prov}"
        elif len(parts) == 2 and re.fullmatch(r"[A-Z]{2}", parts[1]):
            s = f"{_title_city(parts[0])}, {parts[1]}"
        elif len(parts) == 2:
            mpost = re.match(r"([A-Z]{2})\s+[A-Z]\d[A-Z]\s*\d[A-Z]\d$", parts[1], re.I)
            if mpost:
                s = f"{_title_city(parts[0])}, {mpost.group(1).upper()}"
    elif len(parts) == 1:
        low = strip_accents(parts[0]).lower()
        prov_full = PROVINCE_ABBR.get(low)
        if prov_full:
            s = {"ON": "Ontario", "QC": "Quebec", "BC": "British Columbia", "AB": "Alberta", "NS": "Nova Scotia", "MB": "Manitoba", "SK": "Saskatchewan"}.get(prov_full, parts[0])
        elif low in CITY_PROVINCE:
            s = f"{_title_city(parts[0])}, {CITY_PROVINCE[low]}"
        elif low.startswith("remote"):
            s = "Remote — Canada"
        else:
            # "Calgary Headquarters", "Toronto (on-site)" etc.
            for city, prov in sorted(CITY_PROVINCE.items(), key=lambda kv: len(kv[0]), reverse=True):
                if re.search(rf"\b{re.escape(city)}\b", low):
                    s = f"{_title_city(city)}, {prov}"
                    break

    if len(s) > 58:
        s = s[:55].rstrip(" ,-") + "…"

    prov = ""
    m2 = re.search(r",\s*([A-Z]{2})$", s)
    if m2:
        prov = m2.group(1)
    elif s.lower() in PROVINCE_ABBR:
        prov = PROVINCE_ABBR[s.lower()]
    if not prov:
        low = strip_accents(s).lower()
        for city, pv in CITY_PROVINCE.items():
            if low.startswith(strip_accents(city)):
                prov = pv
                break
    return s, prov


def infer_work_mode(title: str, raw_location: str, source_mode: str = "") -> str:
    sm = (source_mode or "").strip().lower()
    if sm in {"remote"}:
        return "Remote"
    if sm in {"hybrid"}:
        return "Hybrid"
    if sm in {"onsite", "on-site", "on_site"}:
        return "On-site"
    text = f"{title} {raw_location}".lower()
    if re.search(r"\bremote\b|work from home|telework|télétravail", text):
        return "Remote"
    if re.search(r"\bhybrid\b|hybride", text):
        return "Hybrid"
    return ""


def parse_date(value) -> str:
    """Normalize dates / datetimes to YYYY-MM-DD in UTC."""
    if not value:
        return ""
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value, tz=timezone.utc).date().isoformat()
        except Exception:
            return ""
    s = str(value).strip()
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    for fmt in ("%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(s[:20], fmt).date().isoformat()
        except Exception:
            pass
    return ""


def age_days(posted_at: str, today: date | None = None) -> int | None:
    d = parse_date(posted_at)
    if not d:
        return None
    try:
        dt = date.fromisoformat(d)
    except Exception:
        return None
    today = today or date.today()
    return max(0, (today - dt).days)


def freshness_score(posted_at: str, today: date | None = None) -> float:
    """100 for today, declining linearly to 0 after 22 days."""
    age = age_days(posted_at, today)
    if age is None:
        return 45.0
    return float(max(0, 100 - age * 4.5))


def adjust_match_score(score: int | float | None, lengths) -> int | None:
    """Server-side term-fit guardrail so long placements don't top the list.

    * If every listed option is 12+ months: -8 (conflicts with a 4-month summer).
    * If every listed option is 8+ months: -4 (moderate concern; 4/8+ options are fine).
    * A role offering any 4-month stream, or with no stated length, is unchanged.
    """
    if score is None:
        return None
    try:
        nums = []
        for n in (lengths or []):
            if isinstance(n, str) and not n.strip().isdigit():
                continue
            nums.append(int(n))
        if nums:
            shortest = min(nums)
            if shortest >= 12:
                score -= 8
            elif shortest >= 8:
                score -= 4
    except Exception:
        pass
    return int(max(0, min(100, round(float(score)))))


def rank_score(match_score: int | float | None, posted_at: str, today: date | None = None) -> float:
    """Default ordering: 82% resume match + 18% freshness."""
    if match_score is None:
        return 0.0
    return round(0.82 * float(match_score) + 0.18 * freshness_score(posted_at, today), 1)


def score_band(score: int | None) -> str:
    if score is None:
        return "Unscored"
    if score >= 85:
        return "Exceptional"
    if score >= 75:
        return "Strong"
    if score >= 62:
        return "Good"
    if score >= 48:
        return "Stretch"
    return "Weak"


def category_meta() -> dict:
    return {
        "Data & Analytics": {"short": "Data", "color": "teal"},
        "AI & Machine Learning": {"short": "AI/ML", "color": "blue"},
        "Actuarial & Insurance": {"short": "Actuarial", "color": "amber"},
        "Quant & Finance": {"short": "Quant/Finance", "color": "green"},
        "Business & Strategy": {"short": "Business", "color": "plum"},
        "Product & Tech": {"short": "Product/Tech", "color": "slate"},
        "Other": {"short": "Other", "color": "gray"},
    }


COMPANY_ALIASES = {
    "royal bank of canada": "rbc", "rbc": "rbc", "rbcglobal1": "rbc",
    "bank of montreal": "bmo", "bmo": "bmo",
    "the toronto-dominion bank": "td", "td bank": "td", "td": "td",
    "canadian national railway": "cn", "cn": "cn",
    "pricewaterhousecoopers (pwc)": "pwc", "pwc": "pwc",
    "mackenzie investments": "mackenzie", "mackenzie": "mackenzie",
    "manulife financial": "manulife", "manulife": "manulife",
    "sun life financial": "sun life", "sun life": "sun life",
    "canada life": "canada life",
    "hewlett packard enterprise": "hpe", "hpe": "hpe",
    "international business machines": "ibm", "ibm": "ibm",
    "amazon web services": "amazon", "amazon": "amazon",
}

_TITLE_NOISE_RE = re.compile(
    r"\b(summer|winter|fall|spring|2026|2027|2028|4|8|12|16|months?|month|"
    r"intern|interns|internship|internships|co-?op|coop|student|students|"
    r"undergraduate|full-?time|part-?time)\b",
    re.I,
)


def company_key(company: str) -> str:
    c = strip_accents(clean_ws(company)).lower().strip(" .,")
    return COMPANY_ALIASES.get(c, c)


_COMPANY_DISPLAY = {
    "rbc": "Royal Bank of Canada",
    "rbcglobal1": "Royal Bank of Canada",
    "royal bank of canada": "Royal Bank of Canada",
    "bmo": "BMO",
    "bank of montreal": "BMO",
    "mackenzie investment": "Mackenzie Investments",
    "mackenzie investments": "Mackenzie Investments",
    "klick": "Klick Health",
    "klick health": "Klick Health",
    "hewlett packard enterprise": "HPE",
    "hpe": "HPE",
    "pwc": "PwC",
    "pricewaterhousecoopers (pwc)": "PwC",
    "td": "TD Bank",
    "td bank": "TD Bank",
    "doordashcanada": "DoorDash",
    "towerresearchcapital": "Tower Research Capital",
    "squarepointcapital": "Squarepoint Capital",
    "shyftlabs": "ShyftLabs",
    "rivianvw.tech": "Rivian & Volkswagen Group Technologies",
    "rivian and volkswagen group technologies": "Rivian & Volkswagen Group Technologies",
    "tranetechnologies": "Trane Technologies",
    "telus digital": "TELUS Digital",
}


def display_company(company: str) -> str:
    """Consistent employer name for display (dedupe keys use company_key separately)."""
    c = clean_ws(company)
    return _COMPANY_DISPLAY.get(c.lower(), c)


def base_title(title: str) -> str:
    """Title with term/length/level noise removed — used only for duplicate grouping."""
    t = strip_accents(title or "").lower()
    t = re.sub(r"\([^)]*\)", " ", t)
    t = re.sub(r"\[[^\]]*\]", " ", t)
    # Strip trailing year/length fragments and leading term prefixes.
    t = re.sub(r"[-–—|,]\s*(?:summer\s*)?(?:20\d\d|4|8|12|16)\s*(?:months?|mo)?\s*$", " ", t)
    t = re.sub(r"^(?:20\d\d\s+)?(?:summer|winter|fall|spring)\s*(?:20\d\d)?\s*[-–—:,]*\s*", " ", t)
    t = t.replace("&", " and ")
    t = _TITLE_NOISE_RE.sub(" ", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    # Small connector words shouldn't make two otherwise identical titles look different.
    words = [w for w in t.split() if w not in {"and", "the", "of", "for", "in", "to", "a", "an"}]
    return " ".join(words)


def city_key(location: str) -> str:
    c = strip_accents(location or "").split(",")[0].strip().lower()
    # Treat "remote — canada" variants as one bucket.
    if c.startswith("remote"):
        return "remote"
    return c


def ats_uid(job: dict) -> str:
    """Stable ATS-level id when two trackers link the same requisition via different hosts."""
    u = (job.get("url") or "").lower()
    comp = company_key(job.get("company", ""))
    m = re.search(r"careers\.qualcomm\.com/careers/job/(\d+)", u) or re.search(r"qualcomm\.eightfold\.ai/careers/job/(\d+)", u)
    if m:
        return f"{comp}:qcom:{m.group(1)}"
    if "myworkdayjobs.com" in u:
        m = re.search(r"_([a-z0-9-]+?)(?:-\d+)?/?$", u.split("?")[0])
        if m:
            rid = re.sub(r"-\d+$", "", m.group(1))
            if len(rid) >= 4:
                return f"{comp}:wd:{rid}"
    m = re.search(r"icims\.com/jobs/(\d+)", u)
    if m:
        return f"{comp}:icims:{m.group(1)}"
    m = re.search(r"smartrecruiters\.com/[^/]+/(\d+)", u)
    if m:
        return f"{comp}:sr:{m.group(1)}"
    return ""


def dedupe_job_rows(rows: list[dict]) -> list[dict]:
    """Collapse cross-tracker and Workday-mirror duplicates for the public feed.

    Rows should already be filtered to the scored feed. The highest-scoring duplicate
    wins (ties prefer the clean structured tracker), keeping the output stable.
    """
    src_rank = {"coawp": 0, "dreamwork": 1, "simplify": 2, "aplyr": 3}
    ordered = sorted(
        rows,
        key=lambda r: (
            -(r.get("match_score") or 0),
            src_rank.get(r.get("source"), 9),
            -len(r.get("lengths") or []),
            0 if r.get("description_status") == "ok" else 1,
            r.get("first_seen_at") or "",
            r.get("id") or "",
        ),
    )
    claimed: dict[str, str] = {}
    groups: dict[str, list[dict]] = {}
    secondary: dict[str, list[str]] = {}
    out: list[dict] = []
    for row in ordered:
        comp = company_key(row.get("company", ""))
        city = city_key(row.get("primary_location", ""))
        bt = base_title(row.get("title", ""))
        salary = clean_ws(row.get("salary", "")).lower()
        keys = []
        if bt:
            keys.append(f"t:{comp}|{bt}|{city}")
        uid = ats_uid(row)
        if uid:
            keys.append(f"a:{uid}|{city}")
        sig = f"s:{bt}|{city}|{salary}" if bt and salary else ""
        group_id = None
        for k in keys:
            if k in claimed:
                group_id = claimed[k]
                break
        # Subsidiary/parent double-posts (e.g. Activision + Demonware with the studio named in the title):
        # same normalized title + city + pay, and one company name literally appears in the other title.
        if group_id is None and sig:
            bt_tokens = set(bt.split())
            for gid in secondary.get(sig, []):
                for g in groups.get(gid, []):
                    gc = company_key(g.get("company", ""))
                    g_bt = base_title(g.get("title", ""))
                    if (gc and gc.replace(" ", "") in bt.replace(" ", "")) or (comp and comp.replace(" ", "") in g_bt.replace(" ", "")):
                        group_id = gid
                        break
                if group_id:
                    break
        if group_id is None:
            group_id = row["id"]
            groups[group_id] = []
            out.append(row)
            if sig:
                secondary.setdefault(sig, []).append(group_id)
        groups[group_id].append(row)
        for k in keys:
            claimed.setdefault(k, group_id)
    for row in out:
        g = groups.get(row["id"], [row])
        row["duplicate_count"] = len(g) - 1
        row["also_listed"] = [
            {"id": x["id"], "source": x.get("source", ""), "url": x.get("url", "")}
            for x in g[1:]
        ]
    return out


def display_location_short(locations: list[str]) -> str:
    if not locations:
        return "Canada"
    first = locations[0]
    if len(locations) == 1:
        return first
    return f"{first} +{len(locations) - 1}"
