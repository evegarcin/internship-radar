"""Live source ingestion: GitHub-maintained 2027 internship trackers.

Every source here is public, free, and refreshed frequently by its maintainers:
  * coawp-com/Canadian-Internships-2027  (all Canadian internships, refreshed every ~2h)
  * dreamworkhq/Open-Tech-Internships-2027 (international JSON; Canadian roles, refreshed often)
  * SimplifyJobs/Summer2027-Internships (README table; refreshed at least daily)
  * aplyr/Summer2027-Internships (US roles; used only for the strict visa-check lane)
"""
from __future__ import annotations

import html
import json
import os
import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

import requests

from .pay import normalize_listing_pay
from .textutil import (
    canonical_url,
    clean_ws,
    infer_work_mode,
    make_job_id,
    normalize_location,
    parse_date,
)

SOURCES = {
    "coawp": {
        "label": "Canadian Internships 2027",
        "repo": "coawp-com/Canadian-Internships-2027",
        "url": "https://raw.githubusercontent.com/coawp-com/Canadian-Internships-2027/main/listings.json",
    },
    "dreamwork": {
        "label": "Open Tech Internships 2027",
        "repo": "dreamworkhq/Open-Tech-Internships-2027",
        "url": "https://raw.githubusercontent.com/dreamworkhq/Open-Tech-Internships-2027/main/data/international-listings.json",
    },
    "simplify": {
        "label": "Simplify / Pitt CSC",
        "repo": "SimplifyJobs/Summer2027-Internships",
        "url": "https://raw.githubusercontent.com/SimplifyJobs/Summer2027-Internships/dev/README.md",
    },
    "linkedin": {
        "label": "LinkedIn Jobs",
        "repo": "linkedin.com/jobs",
        "url": "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search",
    },
    "aplyr": {
        "label": "Aplyr Summer 2027",
        "repo": "aplyr/Summer2027-Internships",
        "url": "https://raw.githubusercontent.com/aplyr/Summer2027-Internships/main/data/listings.json",
    },
}

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
HEADERS = {"User-Agent": UA, "Accept-Language": "en-CA,en;q=0.9"}


@dataclass
class SourceFetch:
    name: str
    ok: bool
    jobs: list[dict[str, Any]] = field(default_factory=list)
    error: str = ""
    raw_count: int = 0
    fetched_at: str = ""
    generated_at: str = ""


def _get(url: str, timeout: int = 35) -> requests.Response:
    r = requests.get(url, headers=HEADERS, timeout=timeout)
    r.raise_for_status()
    return r


# ---------------------------------------------------------------------------
# Role-family classification / candidate filtering
# ---------------------------------------------------------------------------

QUANT_STRONG_RE = re.compile(
    r"\b(data|analytic|analytics|statistic|statistics|actuar|quant|quantitative|financ|financial|"
    r"investment|investor|banking|capital markets|risk|business|intelligence|research|strategy|"
    r"strategic|consult|economic|econometric|pricing|underwriting|insurance|portfolio|treasury|"
    r"audit|accounting|tax|supply chain|procurement|planning|insight|reporting|forecast|optimiz|"
    r"model|machine learning|artificial intelligence|ai|ml|simulation|operations research|"
    r"analyst|analysis|valuation|trading|markets|wealth|credit|actuarial|data science|"
    r"bi\b|bi |business intelligence|corporate development|commercial|product|program management|"
    r"project management|process|performance|technology analyst|systems analyst|informatics)\b",
    re.I,
)

BIZ_FUNCTION_RE = re.compile(
    r"\b(data|analytic|analytics|statistic|actuar|quant|financ|investment|banking|capital markets|"
    r"risk|business|intelligence|research|strategy|strategic|consult|economic|pricing|underwriting|"
    r"insurance|portfolio|treasury|audit|accounting|tax|supply chain|procurement|planning|insight|"
    r"reporting|forecast|optimiz|model|performance|process|product|project|policy|operations research|"
    r"corporate development|sustainability|esg|transformation|innovation|ventures|commercial|"
    r"bi\b|business intelligence|corporate strategy|market research|analyst|analysis)\b",
    re.I,
)

LOW_FIT_TITLE_RE = re.compile(
    r"\b(nurse|nursing|clinical|labour|labor|maintenance|warehouse|cook|bistro|clerk|clerical|tour|"
    r"recreation|forestry|forest|wastewater|roads|septic|by-law|emergency|paramedic|firefighter|"
    r"police|personal support|psw|pharmacy|pharmac|agronom|canola|geolog|geochem|mechanical|"
    r"electrical|civil|chemical|process engineer|production engineer|environmental engineer|"
    r"technician|technologist|millwright|welder|electrician|plumber|hvac|driver|shipper|receiver|"
    r"cashier|barista|server|housekeep|security guard|childcare|early childhood|teacher|tutor|"
    r"social work|fundrais|tourism|graphic|interior design|ux designer|ui designer|content designer|"
    r"medical|dental|veterin|occupational health|ehs|safety|drafter|drafting|cad|surveyor|estimator|"
    r"buyer|merchandis|recruit|human resources|talent acquisition|marketing coordinator|"
    r"communications|social media|sales representative|account executive|business development|"
    r"customer service|administrative|administrator|receptionist|data entry|facilit|facilities|parks|"
    r"trails|marina|mailroom|store leadership|management trainee|crop inputs|people & culture|"
    r"pension|records|events?|travel|public works|logistics|planificateur|candlelight|dairy|"
    r"community services|support worker|operator|attendant|financial planner|space services|"
    r"workplace advisory|service offer|channel performance|value delivery|operations support|"
    r"adjudicative|warehouse|production summer|research student - high school|high school)\b",
    re.I,
)

ADVANCED_DEGREE_RE = re.compile(
    r"\b(phd|ph\.d|doctoral|mba|master'?s|masters|graduate student|postdoc|post-doc|law student|j\.?d)\b",
    re.I,
)

OTHER_TERM_RE = re.compile(r"\b(winter|fall|spring)\s*2027\b|\b(january|september|december)\s*2027\b", re.I)


def infer_terms_from_title(title: str) -> list[str]:
    t = (title or "").lower()
    terms: list[str] = []
    if re.search(r"summer\s*['’]?27|summer\s*2027|2027\s*summer|may\s*2027|may[-–]aug", t) or (
        re.search(r"\bsummer\b", t) and re.search(r"\b2027\b", t) and not re.search(r"\b(?:winter|fall|spring)\b", t)
    ):
        terms.append("Summer 2027")
    if re.search(r"summer\s*2028|2028\s*summer|may\s*2028", t):
        terms.append("Summer 2028")
    if re.search(r"winter\s*['’]?27|winter\s*2027|january\s*2027|jan\s*2027|winter\s*term", t):
        terms.append("Winter 2027")
    if re.search(r"fall\s*['’]?27|fall\s*2027|september\s*2027|sept\s*2027", t):
        terms.append("Fall 2027")
    if re.search(r"spring\s*['’]?27|spring\s*2027", t):
        terms.append("Spring 2027")
    return terms


def infer_lengths_from_title(title: str) -> list[int]:
    """Pull placement lengths out of titles like '(4-8 months)' or '12 Months'."""
    t = (title or "").lower().replace("–", "-").replace("—", "-")
    found: list[int] = []
    for m in re.finditer(r"months?\b|mos?\b", t):
        prefix = t[max(0, m.start() - 26):m.start()]
        seq = re.search(r"((?:\d{1,2}\s*(?:[-/,]|to|or|and)?\s*)+)$", prefix)
        if not seq:
            continue
        raw = re.sub(r"(?<!\d)20\d{2}(?!\d)", " ", seq.group(1))
        nums = [int(x) for x in re.findall(r"(?<!\d)\d{1,2}(?!\d)", raw) if 1 <= int(x) <= 24]
        if not nums:
            continue
        if len(nums) == 2 and re.search(r"\d\s*(?:-|to)\s*\d", raw):
            lo, hi = sorted(nums)
            step = 4 if hi > lo and (hi - lo) % 4 == 0 else 1
            nums = list(range(lo, hi + 1, step))
        for n in nums:
            if n not in found:
                found.append(n)
    return sorted(found)


def classify_role(title: str) -> tuple[str, str]:
    """Best-effort (field, category) for sources that don't provide one."""
    t = (title or "").lower()
    if re.search(r"actuar|insurance|underwriting|claims", t):
        return "finance", "actuarial_insurance"
    if re.search(r"engineering|mechanical|electrical|civil|chemical|geolog|geochem|firmware|fpga|hardware|silicon|validation|asics?", t) and not re.search(r"software|computer|data|analytic|\bai\b|\bml\b|machine learning|research engineer", t):
        return "engineering", "engineering"
    if re.search(r"\bquant|trading|capital markets|investment|portfolio|equity|fixed income|asset management", t):
        return "finance", "quantitative_finance"
    if re.search(r"\b(data|analytic|analytics|statistic|bi\b|business intelligence|insight|reporting|research)", t):
        if re.search(r"machine learning|ml\b|\bai\b|artificial intelligence|data scien|deep learning|computer vision|nlp|llm", t):
            return "data", "ai_ml"
        return "data", "data_analytics"
    if re.search(r"machine learning|artificial intelligence|\bai\b|\bml\b|deep learning|computer vision|nlp|llm|research engineer|research scientist", t):
        return "data", "ai_ml"
    if re.search(r"financ|accounting|audit|tax\b|treasury|banking|credit|risk|wealth|financial", t):
        return "finance", "corporate_finance"
    if re.search(r"software|developer|engineer|devops|cloud|full.?stack|backend|frontend|mobile|qa\b|quality assurance|\bit\b|technology|systems|platform|security|cyber", t):
        return "software", "software_engineering"
    if re.search(r"product|project|program|strategy|consult|operations|business|supply chain|procurement|marketing|sales|human resources|\bhr\b", t):
        return "business", "business_operations"
    if "data" in t or "analyst" in t:
        return "data", "data_analytics"
    if "finance" in t or "investment" in t:
        return "finance", "corporate_finance"
    return "other", "other"


def is_relevant_canada_job(job: dict[str, Any]) -> bool:
    """Pre-LLM recall filter. Deliberately generous inside quantitative/business families."""
    terms = job.get("terms") or []
    if terms and "Summer 2027" not in terms:
        return False
    if job.get("advanced_degree"):
        return False
    title = job.get("title") or ""
    if not title:
        return False
    if ADVANCED_DEGREE_RE.search(title):
        return False
    # A 2028/2026 posting is not a Summer 2027 internship even if the tracker says 2027 overall.
    if re.search(r"\b(2025|2026|2028|2029)\b", title) and not re.search(r"\b2027\b", title):
        return False
    field_name = job.get("field") or "other"
    category = job.get("category") or "other"
    strong = bool(QUANT_STRONG_RE.search(title))

    if field_name in {"data", "finance", "insurance"}:
        keep = True
    elif field_name == "software":
        # Software roles are stretches; keep them in scoring, but not doctoral / pure firmware stuff.
        keep = True
    elif field_name == "business":
        keep = category in {"business_operations", "consulting_strategy"} and bool(BIZ_FUNCTION_RE.search(title))
    elif field_name == "product_design":
        keep = category == "product_project" and bool(
            re.search(r"business|analyst|analysis|strategy|product|data|research|financ|consult|planning|innovation|transformation|operations", title, re.I)
        )
    elif field_name in {"engineering", "science_health", "it_security", "other"}:
        keep = strong and bool(
            re.search(r"\b(data|analytic|analytics|statistic|actuar|quant|financ|investment|risk|business|research|strategy|consult|economic|pricing|underwriting|insurance|portfolio|optimiz|model|machine learning|artificial intelligence|\bai\b|simulation|operations research|informatics|health economics)\b", title, re.I)
        )
    else:
        keep = False

    if not keep:
        return False

    # Drop clearly unrelated roles unless the title is genuinely quantitative.
    if LOW_FIT_TITLE_RE.search(title) and not strong:
        return False
    # Drop explicitly non-data business roles even if they contain a generic word.
    if field_name == "business" and re.search(r"human resources|\bhr\b|people & culture|marketing|communications|social media", title, re.I):
        return False
    if field_name == "software" and re.search(r"firmware|fpga|hardware|embedded|silicon|validation|asics?", title, re.I):
        return False
    if field_name == "other":
        return False
    return True


# ---------------------------------------------------------------------------
# Per-source normalizers
# ---------------------------------------------------------------------------

def _job(
    *,
    source: str,
    source_id: str,
    company: str,
    title: str,
    url: str,
    locations: list[str],
    terms: list[str],
    lengths: list[int],
    field_name: str,
    category: str,
    posted_at: str,
    work_mode: str = "",
    languages: list[str] | None = None,
    majors: list[str] | None = None,
    salary: str = "",
    salary_source: str = "",
    advanced_degree: bool = False,
    country: str = "CA",
    raw: dict | None = None,
) -> dict[str, Any]:
    uid = make_job_id(url, source, source_id)
    return {
        "id": uid,
        "source": source,
        "source_id": str(source_id or ""),
        "company": clean_ws(company),
        "title": clean_ws(title),
        "url": url.strip(),
        "canonical_url": canonical_url(url),
        "locations": locations,
        "primary_location": locations[0] if locations else ("Canada" if country == "CA" else ""),
        "province": "",
        "country": country,
        "work_mode": work_mode,
        "terms": terms,
        "lengths": lengths,
        "languages": languages or [],
        "majors": majors or [],
        "field": field_name,
        "category": category,
        "salary": salary,
        "salary_source": salary_source,
        "posted_at": parse_date(posted_at),
        "advanced_degree": bool(advanced_degree),
        "raw": raw or {},
    }


def _normalize_locations(raw_locations: list[str]) -> tuple[list[str], str]:
    out: list[str] = []
    province = ""
    for raw in raw_locations:
        loc, prov = normalize_location(raw)
        if loc and loc not in out:
            out.append(loc)
            if not province and prov:
                province = prov
    return (out or ["Canada"]), province


def parse_coawp(data: list[dict], today: date | None = None) -> list[dict[str, Any]]:
    jobs: list[dict[str, Any]] = []
    for x in data:
        locs, province = _normalize_locations(x.get("locations") or [])
        title = clean_ws(x.get("title"))
        source_mode = x.get("work_mode") or ""
        raw_mode_text = " ".join(x.get("locations") or []) + " " + source_mode
        job = _job(
            source="coawp",
            source_id=x.get("id", ""),
            company=x.get("company", ""),
            title=title,
            url=x.get("apply_url", ""),
            locations=locs,
            terms=x.get("terms") or [],
            lengths=[int(n) for n in (x.get("lengths") or []) if str(n).isdigit()],
            field_name=x.get("field") or "other",
            category=x.get("category") or "other",
            posted_at=x.get("posted") or "",
            work_mode=infer_work_mode(title, raw_mode_text, source_mode),
            languages=x.get("languages") or [],
            majors=x.get("majors") or [],
            raw=x,
        )
        job["province"] = province
        jobs.append(job)
    return jobs


DREAMWORK_ALIASES = {
    "rbcglobal1": "Royal Bank of Canada",
    "rbc": "Royal Bank of Canada",
    "royal bank of canada": "Royal Bank of Canada",
    "nvidia": "NVIDIA",
    "cgi": "CGI",
    "rbcglobal": "Royal Bank of Canada",
}


def _clean_company(company: str) -> str:
    c = clean_ws(company)
    return DREAMWORK_ALIASES.get(c.lower(), c)


CA_PROVINCE_NAMES_RE = re.compile(
    r"\b(ontario|quebec|british columbia|alberta|nova scotia|manitoba|saskatchewan|new brunswick|"
    r"newfoundland(?:\s+and\s+labrador)?|prince edward island|yukon|northwest territories|nunavut)\b",
    re.I,
)
CA_ABBR_RE = re.compile(
    r"(?:^|,\s*|\s)(ON|BC|QC|AB|NS|MB|SK|PE|YT|NT|NU)(?=\s*(?:,|$|\d|\)))"
)
# NB and NL collide with Dutch province/country codes ("Eindhoven, NB", "Rotterdam, NL");
# only accept them alongside an unmistakably Atlantic-Canadian place name/province.
ATLANTIC_CA_RE = re.compile(
    r"\b(new brunswick|newfoundland|labrador|fredericton|moncton|saint john|st\.?\s*john'?s?|"
    r"mount pearl|corner brook|grand falls|bathurst|miramichi)\b",
    re.I,
)
ATLANTIC_ABBR_RE = re.compile(r"(?:^|,\s*)(NB|NL)(?=\s*(?:,|$|\d))")


def is_canadian_location(raw: str | None) -> bool:
    """True only with an unambiguous Canadian signal (not bare ambiguous city names like Richmond)."""
    s = clean_ws(html.unescape(raw or ""))
    if not s:
        return False
    if re.search(r"\bcanada\b|remote in canada", s, re.I):
        return True
    if CA_PROVINCE_NAMES_RE.search(s):
        return True
    if ATLANTIC_ABBR_RE.search(s) and ATLANTIC_CA_RE.search(s):
        return True
    if CA_ABBR_RE.search(s):
        return True
    return False


def _pick_canadian_locations(raw_locations: list[str], country_hint: str = "CA") -> tuple[list[str], str]:
    """Split multi-location strings and make the Canadian location primary."""
    parts = []
    for raw in raw_locations:
        for part in re.split(r";", raw or ""):
            part = clean_ws(part)
            if part:
                parts.append(part)
    chosen: list[str] = []
    province = ""
    for part in parts:
        if is_canadian_location(part):
            loc, prov = normalize_location(part)
            if loc and loc not in chosen:
                chosen.append(loc)
                if not province and prov:
                    province = prov
    if not chosen and country_hint == "CA" and parts:
        # Dreamwork marks some remote roles as CA with a bare "Remote" location.
        for part in parts:
            loc, prov = normalize_location(part)
            if loc.startswith("Remote"):
                chosen = ["Remote — Canada"]
                break
        if not chosen:
            loc, prov = normalize_location(parts[0])
            chosen, province = [loc or "Canada"], prov
    return chosen, province


DREAMWORK_CANADA_MD = "https://raw.githubusercontent.com/dreamworkhq/Open-Tech-Internships-2027/main/international/canada.md"


def parse_dreamwork_pay_markdown(markdown: str) -> dict[str, str]:
    """Map canonical job URL -> pay string from Dreamwork's Canada markdown table."""
    out: dict[str, str] = {}
    for line in (markdown or "").splitlines():
        if not line.startswith("|") or "---" in line:
            continue
        m = re.search(r"\[[^\]]*\]\((https?://[^)\s]+)\)", line)
        if not m:
            continue
        cols = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cols) < 5:
            continue
        pay_raw = clean_ws(cols[3])
        pay = normalize_listing_pay(pay_raw)
        if pay:
            out[canonical_url(m.group(1))] = pay
    return out


def parse_dreamwork(data: dict, today: date | None = None, pay_map: dict[str, str] | None = None) -> list[dict[str, Any]]:
    jobs: list[dict[str, Any]] = []
    pay_map = pay_map or {}
    for x in data.get("listings") or []:
        raw_loc = x.get("location") or ""
        country_code = (x.get("locationCountryCode") or "").upper()
        is_ca = country_code == "CA" or is_canadian_location(raw_loc)
        if not is_ca:
            continue
        locs, province = _pick_canadian_locations([raw_loc], "CA" if country_code == "CA" else "")
        if not locs:
            continue
        title = clean_ws(x.get("title"))
        terms = infer_terms_from_title(title)
        field_name, category = classify_role(title)
        pay = pay_map.get(canonical_url(x.get("url", "")), "")
        job = _job(
            source="dreamwork",
            source_id=x.get("id", ""),
            company=_clean_company(x.get("company", "")),
            title=title,
            url=x.get("url", ""),
            locations=locs,
            terms=terms,
            lengths=infer_lengths_from_title(title),
            field_name=field_name,
            category=category,
            posted_at=x.get("postedAt") or x.get("firstIndexedAt") or "",
            work_mode=infer_work_mode(title, raw_loc, x.get("remoteType") or ""),
            salary=pay,
            salary_source="listing" if pay else "",
            raw=x,
        )
        job["province"] = province
        jobs.append(job)
    return jobs


SIMPLE_CA_RE = re.compile(
    r"Canada|Toronto|Vancouver|Montreal|Montréal|Ottawa|Calgary|Edmonton|Winnipeg|Halifax|Waterloo|"
    r"Mississauga|Kitchener|Victoria|Remote in Canada|Ontario|Quebec|Alberta|British Columbia|"
    r"Nova Scotia|Manitoba|Saskatchewan|New Brunswick|Newfoundland|Kanata|Markham|Richmond Hill|"
    r"North York|Oakville|Burlington|Guelph|Windsor|Oshawa|Barrie|Sudbury|Laval|Gatineau|Burnaby|"
    r"Surrey|Richmond|Kelowna|Abbotsford|Regina|Saskatoon|Fredericton|Moncton|Charlottetown|"
    r"St\. John's|Saint-Laurent|Brossard|Longueuil|Sherbrooke|Thunder Bay|Kingston|Lethbridge|"
    r"Red Deer|Fort McMurray|Airdrie|Whitehorse|Yellowknife|Iqaluit|Truro|Dartmouth|Bedford",
    re.I,
)


def _strip_tags(raw_html: str) -> str:
    s = re.sub(r"(?i)<br\s*/?>", "; ", raw_html or "")
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(html.unescape(s))
    return clean_ws(s)


def _parse_age(age: str, today: date | None = None) -> str:
    today = today or date.today()
    a = clean_ws(age).lower()
    m = re.match(r"(\d+)\s*([dwmo])", a)
    if not m:
        return today.isoformat()
    n = int(m.group(1))
    unit = m.group(2)
    days = {"d": n, "w": n * 7, "mo": n * 30, "m": n * 30}.get(unit, n)
    return (today - timedelta(days=days)).isoformat()


def parse_simplify(markdown: str, today: date | None = None) -> list[dict[str, Any]]:
    rows = re.findall(
        r"<tr>\n<td>(.*?)</td>\n<td>(.*?)</td>\n<td>(.*?)</td>\n<td>(.*?)</td>\n<td>(.*?)</td>\n</tr>",
        markdown,
        re.S,
    )
    jobs: list[dict[str, Any]] = []
    current_company = ""
    for company_cell, title_cell, loc_cell, app_cell, age_cell in rows:
        company_clean = _strip_tags(company_cell).replace("🔥", "").replace("↳", "").strip()
        is_continuation = "↳" in company_cell or not company_clean
        if not is_continuation and company_clean:
            current_company = company_clean
        company = current_company if is_continuation else company_clean
        if not company:
            continue

        advanced = "🎓" in (title_cell + company_cell)
        flags = "".join(ch for ch in title_cell if ch in "🛂🇺🇸🔒")
        title = _strip_tags(title_cell)
        title = re.sub(r"[🎓🛂🇺🇸🔒]", "", title)
        title = re.sub(r"\s+", " ", title).strip()
        if not title:
            continue

        raw_locations = _strip_tags(loc_cell)
        location_parts = [p.strip() for p in raw_locations.split(";") if p.strip()]
        ca_parts = [p for p in location_parts if is_canadian_location(p)]
        # Unambiguous Canadian signal required — bare "Richmond, VA" must never pass.
        if not ca_parts:
            continue
        locs, province = _pick_canadian_locations(ca_parts, "CA")
        if not locs:
            continue

        link = ""
        for href in re.findall(r'<a href="([^"]+)"', html.unescape(app_cell)):
            if "simplify.jobs/p/" not in href and "utm_source=GHList&utm_medium=company" not in href:
                link = html.unescape(href)
                break
        if not link:
            continue
        link = re.sub(r"[?&](utm_source|ref)=Simplify", lambda m: "", link)
        link = link.replace("?&", "?").rstrip("?&")

        terms = infer_terms_from_title(title) or ["Summer 2027"]
        field_name, category = classify_role(title)
        job = _job(
            source="simplify",
            source_id=canonical_url(link),
            company=_clean_company(company),
            title=title,
            url=link,
            locations=locs,
            terms=terms,
            lengths=infer_lengths_from_title(title),
            field_name=field_name,
            category=category,
            posted_at=_parse_age(_strip_tags(age_cell), today),
            work_mode=infer_work_mode(title, raw_locations, ""),
            advanced_degree=advanced,
            raw={
                "flags": flags,
                "advanced_degree": advanced,
                "age": _strip_tags(age_cell),
                "raw_locations": raw_locations,
            },
        )
        job["province"] = province
        jobs.append(job)
    return jobs


def parse_aplyr(data: dict) -> list[dict[str, Any]]:
    """US roles with prior H-1B sponsorship history. NOT yet visa-verified.

    These are candidates for the strict visa lane only: pipeline later reads the
    actual posting and keeps a role only if the job text explicitly offers visa
    sponsorship and has no citizenship / clearance restriction.
    """
    open_jobs = data.get("open") or {}
    values = open_jobs.values() if isinstance(open_jobs, dict) else open_jobs
    jobs: list[dict[str, Any]] = []
    for x in values:
        title = clean_ws(x.get("title"))
        if not title or x.get("noSponsorship") or x.get("usCitizenship"):
            continue
        if x.get("section") not in {"data", "quant", "swe"}:
            continue
        if ADVANCED_DEGREE_RE.search(title):
            continue
        field_name, category = classify_role(title)
        if field_name not in {"data", "finance", "software"}:
            continue
        if not QUANT_STRONG_RE.search(title):
            continue
        locs, province = _normalize_locations(x.get("locations") or ["United States"])
        locs = ["Remote — US" if lc.lower().startswith("remote") and "canada" in lc.lower() else lc for lc in locs]
        job = _job(
            source="aplyr",
            source_id=x.get("id", ""),
            company=x.get("company", ""),
            title=title,
            url=x.get("url", ""),
            locations=locs,
            terms=infer_terms_from_title(title) or ["Summer 2027"],
            lengths=[],
            field_name=field_name,
            category=category,
            posted_at=x.get("posted") or "",
            salary=normalize_listing_pay(x.get("pay") or ""),
            salary_source="listing" if x.get("pay") else "",
            country="US",
            work_mode="Remote" if x.get("remote") else infer_work_mode(title, " ".join(x.get("locations") or [])),
            raw=x,
        )
        job["province"] = province
        job["visa_verified"] = False
        job["aplyr_url"] = x.get("url") or ""
        job["sponsors_h1b_history"] = bool(x.get("sponsorsH1B"))
        job["section"] = x.get("section")
        jobs.append(job)
    return jobs


# ---------------------------------------------------------------------------
# LinkedIn (public guest job search cards; rotated keyword queries)
# ---------------------------------------------------------------------------

LINKEDIN_QUERIES = [
    "summer 2027 intern",
    "data analyst intern",
    "finance intern",
    "software engineer intern",
    "business analyst intern",
    "actuarial intern",
    "machine learning intern",
    "product management intern",
    "co-op 2027",
    "marketing intern",
]


def parse_linkedin_html(html_text: str, query: str = "") -> list[dict[str, Any]]:
    """Parse LinkedIn's public guest job-search cards into normalized jobs."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html_text or "", "html.parser")
    out: dict[str, dict[str, Any]] = {}
    for card in soup.select("li .base-search-card, .base-search-card"):
        urn = card.get("data-entity-urn") or ""
        jid = urn.rsplit(":", 1)[-1] if urn else ""
        link = card.select_one("a.base-search-card__full-link")
        href = (link.get("href") if link else "") or ""
        if not jid or not jid.isdigit():
            m = re.search(r"/jobs/view/(?:[^/?]+-)?(\d{6,})", href) or re.search(r"(\d{9,})", href)
            jid = m.group(1) if m else ""
        if not jid or not jid.isdigit():
            continue
        title_el = card.select_one(".base-search-card__title")
        comp_el = card.select_one(".base-search-card__subtitle")
        loc_el = card.select_one(".job-search-card__location")
        time_el = card.select_one("time")
        sal_el = card.select_one(".job-search-card__salary-info")
        title = clean_ws(title_el.get_text(" ", strip=True)) if title_el else ""
        company = clean_ws(comp_el.get_text(" ", strip=True)) if comp_el else ""
        raw_loc = clean_ws(loc_el.get_text(" ", strip=True)) if loc_el else ""
        if not title or not company or not raw_loc:
            continue
        if not is_canadian_location(raw_loc):
            continue
        loc, province = normalize_location(raw_loc)
        if not loc:
            continue
        posted = parse_date(time_el.get("datetime") or "") if time_el else ""
        salary_raw = clean_ws(sal_el.get_text(" ", strip=True)) if sal_el else ""
        salary = normalize_listing_pay(salary_raw)
        terms = infer_terms_from_title(title)
        field_name, category = classify_role(title)
        job = _job(
            source="linkedin",
            source_id=jid,
            company=company,
            title=title,
            url=f"https://www.linkedin.com/jobs/view/{jid}",
            locations=[loc],
            terms=terms,
            lengths=infer_lengths_from_title(title),
            field_name=field_name,
            category=category,
            posted_at=posted,
            work_mode=infer_work_mode(title, raw_loc, ""),
            salary=salary,
            salary_source="listing" if salary else "",
            raw={"query": query, "linkedin_href": href[:300], "salary_raw": salary_raw},
        )
        job["province"] = province
        out[jid] = job
    return list(out.values())


# ---------------------------------------------------------------------------
# Network fetch
# ---------------------------------------------------------------------------

def _fetch_linkedin_source(timeout: int = 20) -> SourceFetch:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    per_sync = max(1, min(len(LINKEDIN_QUERIES), int(os.environ.get("RADAR_LINKEDIN_QUERIES", "5"))))
    try:
        bucket = int(time.time() // max(60, int(os.environ.get("RADAR_SYNC_MINUTES", "10")) * 60))
    except Exception:
        bucket = int(time.time() // 600)
    start = (bucket * per_sync) % len(LINKEDIN_QUERIES)
    queries = [LINKEDIN_QUERIES[(start + i) % len(LINKEDIN_QUERIES)] for i in range(per_sync)]
    jobs: dict[str, dict] = {}
    raw_seen: set[str] = set()
    ok_requests = 0
    last_err = ""
    for i, q in enumerate(queries):
        try:
            r = requests.get(
                SOURCES["linkedin"]["url"],
                params={"keywords": q, "location": "Canada", "start": 0},
                headers=HEADERS, timeout=timeout,
            )
            if r.status_code == 429:
                last_err = "LinkedIn rate-limited one query (HTTP 429)"
                time.sleep(0.7)
                continue
            if r.status_code != 200:
                last_err = f"LinkedIn HTTP {r.status_code}"
                continue
            ok_requests += 1
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(r.text, "html.parser")
            raw_seen.update(c.get("data-entity-urn") or "" for c in soup.select(".base-search-card"))
            for j in parse_linkedin_html(r.text, query=q):
                jobs.setdefault(j["id"], j)
        except Exception as e:
            last_err = f"LinkedIn {type(e).__name__}"
        if i < len(queries) - 1:
            time.sleep(0.55)
    if ok_requests == 0:
        return SourceFetch(name="linkedin", ok=False, error=last_err or "LinkedIn unavailable", fetched_at=now)
    return SourceFetch(
        name="linkedin", ok=True, jobs=list(jobs.values()), raw_count=len([x for x in raw_seen if x]),
        fetched_at=now, generated_at=", ".join(f"{q}" for q in queries),
        error=last_err,
    )


def fetch_source(name: str, timeout: int = 45) -> SourceFetch:
    meta = SOURCES[name]
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if name == "linkedin":
        try:
            return _fetch_linkedin_source(timeout=min(timeout, 20))
        except Exception as e:
            return SourceFetch(name="linkedin", ok=False, error=f"LinkedIn {type(e).__name__}: {e}", fetched_at=now)
    try:
        r = _get(meta["url"], timeout=timeout)
        if name == "coawp":
            data = r.json()
            jobs = parse_coawp(data)
            raw_count = len(data)
            generated = ""
        elif name == "dreamwork":
            data = r.json()
            pay_map: dict[str, str] = {}
            try:
                mr = _get(DREAMWORK_CANADA_MD, timeout=timeout)
                pay_map = parse_dreamwork_pay_markdown(mr.text)
            except Exception:
                pay_map = {}
            jobs = parse_dreamwork(data, pay_map=pay_map)
            raw_count = len(data.get("listings") or [])
            generated = str(data.get("generatedAt") or "")
        elif name == "simplify":
            jobs = parse_simplify(r.text)
            raw_count = len(re.findall(r"<tr>\n<td>", r.text))
            generated = ""
        elif name == "aplyr":
            data = r.json()
            jobs = parse_aplyr(data)
            raw_count = len(data.get("open") or {})
            generated = ""
        else:
            raise ValueError(f"Unknown source {name}")
        return SourceFetch(
            name=name,
            ok=True,
            jobs=jobs,
            raw_count=raw_count,
            fetched_at=now,
            generated_at=generated,
        )
    except Exception as e:  # network or parse failure — keep existing DB data
        return SourceFetch(name=name, ok=False, error=f"{type(e).__name__}: {e}", fetched_at=now)
