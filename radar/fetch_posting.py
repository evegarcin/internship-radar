"""Fetch the actual employer posting (text + apply link) for a tracked job.

Primary adapters: Workday CXS, Greenhouse, Lever, Ashby, SmartRecruiters,
Workable, Dayforce, Phenom (microdata) and generic JSON-LD JobPosting pages.
Everything degrades gracefully: if a posting cannot be fetched, the UI still
shows the structured snapshot and a link to the original posting.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qs, urlparse

import requests
from bs4 import BeautifulSoup

from .pay import extract_pay_from_text
from .textutil import canonical_url, clean_ws, normalize_location, parse_date

CLOSED_RE = re.compile(
    r"(?:no longer accepting (?:applications|new applications)(?!\s+from\s+(?:agenc|third))|"
    r"this (?:job|position|posting|role|requisition) (?:is|has been|was) (?:now )?(?:closed|filled|removed|no longer available)|"
    r"(?:job )?posting (?:is|has been) closed|position (?:is|has been) filled|"
    r"applications? (?:are|is) (?:now )?closed|posting is no longer available|"
    r"this job (?:is )?no longer available|sorry, this (?:job|position) (?:is )?no longer)",
    re.I,
)


def looks_closed_text(text: str) -> bool:
    """Strong phrases indicating a posting is closed/filled (not 'not accepting agency submissions')."""
    if not text:
        return False
    sample = (text or "")[:6000]
    return bool(CLOSED_RE.search(sample))

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
BROWSER_HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-CA,en;q=0.9",
    "Cache-Control": "no-cache",
}
JSON_HEADERS = {
    "User-Agent": UA,
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-CA,en;q=0.9",
}
MAX_TEXT = 24000

_BOARD_CACHE: dict[str, tuple[float, dict]] = {}


@dataclass
class PostingResult:
    text: str = ""
    html: str = ""
    status: str = "unavailable"   # ok | partial | unavailable
    meta: dict[str, Any] = field(default_factory=dict)
    updates: dict[str, Any] = field(default_factory=dict)
    error: str = ""
    closed: bool = False

    @property
    def ok(self) -> bool:
        return self.status in {"ok", "partial"} and len(self.text.strip()) >= 40


def _norm_text(text: str) -> str:
    text = (text or "").replace("\xa0", " ").replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.split("\n")]
    out: list[str] = []
    blank = 0
    for ln in lines:
        if not ln:
            blank += 1
            if blank <= 1 and out:
                out.append("")
            continue
        blank = 0
        # Collapse single-character bullet artifacts and repeated bullets.
        out.append(ln)
    cleaned = "\n".join(out).strip()
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    if len(cleaned) > MAX_TEXT:
        cleaned = cleaned[:MAX_TEXT].rsplit("\n", 1)[0] + "\n\n… (posting continues on the employer site)"
    return cleaned


def _unescape_markup(raw: str) -> str:
    """Some ATS APIs return HTML entities as the HTML string itself (`&lt;div&gt;`)."""
    if not raw:
        return raw
    if "&lt;" in raw and raw.count("<") <= raw.count("&lt;"):
        import html as _html
        raw = _html.unescape(raw)
    return raw


def html_to_text(raw_html: str) -> str:
    if not raw_html:
        return ""
    raw_html = _unescape_markup(raw_html)
    soup = BeautifulSoup(raw_html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "nav", "footer"]):
        tag.decompose()
    for br in soup.find_all("br"):
        br.replace_with("\n")
    for li in soup.find_all("li"):
        li.insert(0, "• ")
        li.append("\n")
    for tag in soup.find_all(["p", "div", "section", "article", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "tr", "table"]):
        # Only add block newlines for containers that actually hold text or list items.
        if tag.name in {"ul", "ol", "table"}:
            tag.append("\n")
        else:
            tag.append("\n")
    text = soup.get_text("")
    # get_text("") still merges adjacent inline spans nicely; collapse horizontal runs.
    lines = []
    for ln in text.split("\n"):
        ln = re.sub(r"[ \t\u200b\ufeff]+", " ", ln).strip(" \t\u200b\ufeff")
        ln = re.sub(r"^#{1,6}\s*", "", ln).strip()
        # Workday sometimes emits leading bullet glyphs as separate lines.
        ln = re.sub(r"^(?:[•●▪◦·]\s*){2,}", "• ", ln)
        if ln in {"•", "-", "*", "●", "▪", "#", "##", "###", "####"}:
            continue
        if ln:
            lines.append(ln)
    # Reinsert paragraph breaks only where HTML blocks created big gaps is hard after get_text;
    # keep list items on their own lines and join loose text lines sensibly.
    out: list[str] = []
    for i, ln in enumerate(lines):
        if out:
            prev = out[-1]
            prev_is_bullet = prev.startswith("•")
            cur_is_bullet = ln.startswith("•")
            # New line for bullets; otherwise only when previous line looks like a heading/end.
            if cur_is_bullet:
                out.append("")
            elif prev_is_bullet:
                if not re.match(r"^[a-z(]", ln) or re.search(r"[.!?:;)]$", prev):
                    out.append("")
            elif re.search(r"[.!?:)]$", prev) and len(prev) > 35:
                out.append("")
            elif len(prev) < 58 and not re.search(r"[,;]$", prev) and not re.match(r"^[a-z,;)]", ln):
                out.append("")
        out.append(ln)
    return _norm_text("\n".join(out))


def _clean_text(text: str) -> str:
    lines = []
    for ln in (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        ln = re.sub(r"[ \t\u200b\ufeff]+", " ", ln).strip()
        ln = re.sub(r"^#{1,6}\s*", "", ln).strip()
        if ln in {"#", "##", "###", "####"}:
            continue
        if ln:
            lines.append(ln)
    out: list[str] = []
    for ln in lines:
        if out and out[-1].startswith("•") and not ln.startswith("•") and not re.match(r"^[a-z(]", ln):
            out.append("")
        elif out and not ln.startswith("•") and len(out[-1]) < 58 and re.search(r"[.!?:)]$", out[-1]):
            out.append("")
        out.append(ln)
    return _norm_text("\n".join(out))


def _jsonld_jobposting(soup: BeautifulSoup) -> dict | None:
    candidates: list[Any] = []
    for tag in soup.find_all("script", type=re.compile("ld\\+json", re.I)):
        raw = tag.string or tag.get_text() or ""
        raw = raw.strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except Exception:
            # Some sites wrap JSON-LD in HTML comments / CDATA.
            try:
                data = json.loads(re.sub(r"^\s*<!--|-->\s*$", "", raw))
            except Exception:
                continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            item = stack.pop()
            if isinstance(item, list):
                stack.extend(item)
            elif isinstance(item, dict):
                candidates.append(item)
                if "@graph" in item:
                    stack.extend(item["@graph"] if isinstance(item["@graph"], list) else [item["@graph"]])
    for item in candidates:
        t = item.get("@type")
        if t == "JobPosting" or (isinstance(t, list) and "JobPosting" in t):
            return item
    return None


def _office_location(loc: Any) -> str:
    """Extract a human location from schema.org jobLocation structures."""
    if isinstance(loc, list):
        parts = [_office_location(x) for x in loc]
        return "; ".join([p for p in parts if p])
    if not isinstance(loc, dict):
        return ""
    addr = loc.get("address")
    if isinstance(addr, dict):
        city = addr.get("addressLocality") or ""
        region = addr.get("addressRegion") or ""
        country = addr.get("addressCountry")
        if isinstance(country, dict):
            country = country.get("name") or country.get("addressCountry") or ""
        if city and region:
            return f"{city}, {region}" + (f", {country}" if country and str(country).lower() not in {"ca", "canada"} else "")
        return ", ".join(str(x) for x in [city, region, country] if x and str(x).lower() not in {"ca", "canada"})
    return str(loc.get("name") or "")


def _recursive_find(obj: Any, key: str):
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            found = _recursive_find(v, key)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = _recursive_find(v, key)
            if found is not None:
                return found
    return None


# ---------------------------------------------------------------------------
# ATS adapters
# ---------------------------------------------------------------------------

def _fetch_workday(url: str) -> PostingResult | None:
    p = urlparse(url)
    host = p.netloc.lower()
    if "myworkdayjobs.com" not in host:
        return None
    tenant = host.split(".")[0]
    parts = [x for x in p.path.split("/") if x]
    locales = {"en-us", "en-ca", "fr-ca", "fr", "en", "en-gb", "de", "es"}
    if parts and parts[0].lower() in locales:
        parts = parts[1:]
    if len(parts) < 2 or parts[1].lower() != "job":
        return PostingResult(status="unavailable", error="Unrecognised Workday URL")
    site = parts[0]
    job_path = "/" + "/".join(parts[1:])
    api = f"https://{host}/wday/cxs/{tenant}/{site}{job_path}"
    try:
        r = requests.get(api, headers=JSON_HEADERS, timeout=10)
        if r.status_code != 200:
            return PostingResult(status="unavailable", error=f"Workday HTTP {r.status_code}")
        data = r.json()
    except Exception as e:
        return PostingResult(status="unavailable", error=f"Workday: {type(e).__name__}")
    info = data.get("jobPostingInfo") or {}
    html = info.get("jobDescription") or ""
    text = html_to_text(html)
    if not text:
        return PostingResult(status="unavailable", error="Workday empty description")
    updates: dict[str, Any] = {}
    loc_raw = info.get("location") or ""
    if loc_raw:
        loc, prov = normalize_location(loc_raw)
        if loc and loc != "Canada":
            updates["primary_location"] = loc
            updates["province"] = prov
    posted = parse_date(info.get("startDate") or "")
    if posted:
        updates["posted_at"] = posted
    meta: dict[str, Any] = {
        "ats": "Workday",
        "title": info.get("title") or "",
        "location": loc_raw,
        "posted_on": info.get("postedOn") or "",
        "deadline": re.sub(r"^End Date:\s*", "", info.get("jobPostingEndDateAsText") or ""),
        "req_id": info.get("jobReqId") or "",
        "time_type": info.get("timeType") or "",
    }
    return PostingResult(text=text, html=html, status="ok", meta=meta, updates=updates)


def _fetch_greenhouse(url: str, job: dict) -> PostingResult | None:
    p = urlparse(url)
    host = p.netloc.lower()
    is_gh = "greenhouse.io" in host or "gh_jid" in p.query
    if not is_gh:
        return None
    m = re.search(r"/([^/]+)/jobs/(\d+)", p.path)
    job_id = None
    token = None
    if m:
        token, job_id = m.group(1), m.group(2)
    elif "gh_jid" in p.query:
        job_id = parse_qs(p.query).get("gh_jid", [None])[0]
        # Branded career sites still use the Greenhouse job API if we can infer the board.
        mpath = re.search(r"/(?:job-board|boards?)/([^/]+)/", p.path)
        if mpath:
            token = mpath.group(1)
        else:
            raw = job.get("raw") or {}
            token = raw.get("greenhouse_board") or ""
            if not token:
                token = {
                    "stripe.com": "stripe",
                    "fanduel.careers": "fanduel",
                    "www.fanduel.careers": "fanduel",
                }.get(host, "")
    if not token or not job_id:
        return PostingResult(status="unavailable", error="Greenhouse board token unavailable")
    api = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs/{job_id}?questions=false"
    try:
        r = requests.get(api, headers=JSON_HEADERS, timeout=10)
        if r.status_code != 200:
            return PostingResult(status="unavailable", error=f"Greenhouse HTTP {r.status_code}")
        data = r.json()
    except Exception as e:
        return PostingResult(status="unavailable", error=f"Greenhouse: {type(e).__name__}")
    html = _unescape_markup(data.get("content") or "")
    if not html:
        return PostingResult(status="unavailable", error="Greenhouse empty description")
    text = html_to_text(html)
    loc_raw = (data.get("location") or {}).get("name") or ""
    updates = {}
    if loc_raw:
        loc, prov = normalize_location(loc_raw)
        updates = {"primary_location": loc, "province": prov}
    posted = parse_date(data.get("first_published") or data.get("updated_at") or "")
    if posted:
        updates["posted_at"] = posted
    meta = {
        "ats": "Greenhouse",
        "title": data.get("title") or "",
        "location": loc_raw,
        "deadline": "",
        "req_id": str(data.get("internal_job_id") or ""),
    }
    return PostingResult(text=text, html=html, status="ok" if text else "unavailable", meta=meta, updates=updates)


def _fetch_lever(url: str) -> PostingResult | None:
    p = urlparse(url)
    if p.netloc.lower() != "jobs.lever.co":
        return None
    parts = [x for x in p.path.split("/") if x]
    if len(parts) < 2:
        return PostingResult(status="unavailable", error="Unrecognised Lever URL")
    org, posting_id = parts[0], parts[1]
    if posting_id == "apply" and len(parts) >= 3:
        posting_id = parts[2]
    try:
        r = requests.get(f"https://api.lever.co/v0/postings/{org}/{posting_id}", headers=JSON_HEADERS, timeout=10)
        if r.status_code != 200:
            return PostingResult(status="unavailable", error=f"Lever HTTP {r.status_code}")
        data = r.json()
    except Exception as e:
        return PostingResult(status="unavailable", error=f"Lever: {type(e).__name__}")
    if not data.get("ok", True) and data.get("error"):
        return PostingResult(status="unavailable", error="Lever posting unavailable")
    text_parts: list[str] = []
    html_parts: list[str] = []
    if data.get("descriptionPlain"):
        text_parts.append(data["descriptionPlain"])
    elif data.get("description"):
        text_parts.append(html_to_text(data["description"]))
    html_parts.append(data.get("description") or "")
    for section in data.get("lists") or []:
        if section.get("text"):
            text_parts.append(str(section["text"]))
        if section.get("content"):
            text_parts.append(html_to_text(section["content"]))
            html_parts.append(str(section["content"]))
    if data.get("additionalPlain"):
        text_parts.append(data["additionalPlain"])
    elif data.get("additional"):
        text_parts.append(html_to_text(data["additional"]))
    html_parts.append(data.get("additional") or "")
    text = _clean_text("\n\n".join(text_parts))
    cats = data.get("categories") or {}
    loc_raw = cats.get("location") or ""
    updates: dict[str, Any] = {}
    if loc_raw:
        loc, prov = normalize_location(loc_raw)
        updates = {"primary_location": loc, "province": prov}
    created = data.get("createdAt")
    if created:
        try:
            posted = datetime.fromtimestamp(int(created) / 1000, tz=timezone.utc).date().isoformat()
            updates["posted_at"] = posted
        except Exception:
            pass
    wt = (data.get("workplaceType") or "").lower()
    if wt in {"remote", "hybrid", "on-site", "onsite"}:
        updates["work_mode"] = "Remote" if wt == "remote" else "Hybrid" if wt == "hybrid" else "On-site"
    meta = {
        "ats": "Lever",
        "title": data.get("text") or "",
        "location": loc_raw,
        "deadline": "",
        "req_id": str(data.get("id") or ""),
        "commitment": cats.get("commitment") or "",
    }
    return PostingResult(text=text, html="".join(html_parts), status="ok" if text else "unavailable", meta=meta, updates=updates)


def _fetch_ashby(url: str) -> PostingResult | None:
    p = urlparse(url)
    if p.netloc.lower() != "jobs.ashbyhq.com":
        return None
    parts = [x for x in p.path.split("/") if x]
    if len(parts) < 2:
        return PostingResult(status="unavailable", error="Unrecognised Ashby URL")
    org, posting_id = parts[0], parts[1]
    now = time.time()
    data = None
    cached = _BOARD_CACHE.get(org)
    if cached and now - cached[0] < 600:
        data = cached[1]
    else:
        try:
            r = requests.get(
                f"https://api.ashbyhq.com/posting-api/job-board/{org}?includeCompensation=true",
                headers=JSON_HEADERS, timeout=10,
            )
            if r.status_code == 200:
                data = r.json()
                _BOARD_CACHE[org] = (now, data)
        except Exception:
            data = None
    found = None
    for x in (data or {}).get("jobs") or []:
        if str(x.get("id")) == posting_id:
            found = x
            break
    if not found:
        return None  # fall back to generic JSON-LD (Ashby pages usually include it)
    text = found.get("descriptionPlain") or html_to_text(found.get("descriptionHtml") or "")
    text = _clean_text(text)
    html = found.get("descriptionHtml") or ""
    loc_raw = found.get("location") or ""
    updates: dict[str, Any] = {}
    if loc_raw:
        loc, prov = normalize_location(loc_raw)
        updates = {"primary_location": loc, "province": prov}
    published = parse_date(found.get("publishedAt") or "")
    if published:
        updates["posted_at"] = published
    wt = str(found.get("workplaceType") or "").lower()
    if found.get("isRemote") or wt == "remote":
        updates["work_mode"] = "Remote"
    elif wt == "hybrid":
        updates["work_mode"] = "Hybrid"
    elif wt in {"onsite", "on-site"}:
        updates["work_mode"] = "On-site"
    meta = {
        "ats": "Ashby",
        "title": found.get("title") or "",
        "location": loc_raw,
        "deadline": "",
        "req_id": str(found.get("id") or ""),
        "department": found.get("department") or "",
        "team": found.get("team") or "",
    }
    return PostingResult(text=text, html=html, status="ok" if text else "unavailable", meta=meta, updates=updates)


def _fetch_smartrecruiters(url: str) -> PostingResult | None:
    p = urlparse(url)
    if "smartrecruiters.com" not in p.netloc.lower():
        return None
    m = re.match(r"/([^/]+)/(\d+)", p.path)
    if not m:
        return PostingResult(status="unavailable", error="Unrecognised SmartRecruiters URL")
    company, posting_id = m.group(1), m.group(2)
    try:
        r = requests.get(
            f"https://api.smartrecruiters.com/v1/companies/{company}/postings/{posting_id}",
            headers=JSON_HEADERS, timeout=10,
        )
        if r.status_code != 200:
            return PostingResult(status="unavailable", error=f"SmartRecruiters HTTP {r.status_code}")
        data = r.json()
    except Exception as e:
        return PostingResult(status="unavailable", error=f"SmartRecruiters: {type(e).__name__}")
    sections = ((data.get("jobAd") or {}).get("sections") or {})
    text_parts: list[str] = []
    html_parts: list[str] = []
    for key in ("companyDescription", "jobDescription", "qualifications", "additionalInformation"):
        sec = sections.get(key) or {}
        if sec.get("text"):
            if sec.get("title"):
                text_parts.append(str(sec["title"]))
            text_parts.append(html_to_text(sec["text"]))
            html_parts.append(f"<h3>{sec.get('title','')}</h3>{sec['text']}")
    text = _clean_text("\n\n".join(text_parts))
    loc_obj = data.get("location") or {}
    loc_raw = ", ".join(x for x in [loc_obj.get("city"), loc_obj.get("region")] if x)
    if loc_obj.get("country") and str(loc_obj.get("country")).lower() not in {"ca", "canada"}:
        loc_raw += f", {loc_obj.get('country')}"
    updates: dict[str, Any] = {}
    if loc_raw:
        loc, prov = normalize_location(loc_raw)
        updates = {"primary_location": loc, "province": prov}
    posted = parse_date(data.get("releasedDate") or "")
    if posted:
        updates["posted_at"] = posted
    meta = {
        "ats": "SmartRecruiters",
        "title": data.get("name") or "",
        "location": loc_raw,
        "deadline": "",
        "req_id": str(data.get("jobId") or ""),
        "apply_url": data.get("applyUrl") or data.get("postingUrl") or "",
    }
    return PostingResult(text=text, html="".join(html_parts), status="ok" if text else "unavailable", meta=meta, updates=updates)


def _fetch_workable(url: str) -> PostingResult | None:
    p = urlparse(url)
    if "workable.com" not in p.netloc.lower():
        return None
    shortcode = ""
    account = ""
    m = re.search(r"/j/([A-Za-z0-9]+)", p.path)
    if m:
        shortcode = m.group(1).upper()
    m2 = re.match(r"/([^/]+)/j/", p.path)
    if m2 and m2.group(1) != "j":
        account = m2.group(1)
    if not shortcode:
        return PostingResult(status="unavailable", error="Unrecognised Workable URL")
    try:
        if not account:
            r0 = requests.get(url, headers=BROWSER_HEADERS, timeout=8, allow_redirects=True)
            m3 = re.search(r"apply\.workable\.com/([^/]+)/j/", r0.url)
            account = m3.group(1) if m3 else ""
        if not account:
            return PostingResult(status="unavailable", error="Workable account unavailable")
        r = requests.get(
            f"https://apply.workable.com/api/v2/accounts/{account}/jobs/{shortcode}",
            headers=JSON_HEADERS, timeout=10,
        )
        if r.status_code != 200:
            return PostingResult(status="unavailable", error=f"Workable HTTP {r.status_code}")
        data = r.json()
    except Exception as e:
        return PostingResult(status="unavailable", error=f"Workable: {type(e).__name__}")
    parts: list[str] = []
    html_parts: list[str] = []
    for key in ("description", "requirements", "benefits"):
        val = data.get(key)
        if val:
            parts.append(html_to_text(val))
            html_parts.append(str(val))
    text = _clean_text("\n\n".join(parts))
    loc_obj = data.get("location") or {}
    loc_raw = ", ".join(x for x in [loc_obj.get("city"), loc_obj.get("region")] if x)
    updates: dict[str, Any] = {}
    if loc_raw:
        loc, prov = normalize_location(loc_raw)
        updates = {"primary_location": loc, "province": prov}
    posted = parse_date(data.get("published") or "")
    if posted:
        updates["posted_at"] = posted
    if data.get("remote"):
        updates["work_mode"] = "Remote"
    elif data.get("workplace") in {"hybrid", "onsite", "on-site"}:
        updates["work_mode"] = "Hybrid" if data["workplace"] == "hybrid" else "On-site"
    meta = {
        "ats": "Workable",
        "title": data.get("title") or "",
        "location": loc_raw,
        "deadline": "",
        "req_id": str(data.get("shortcode") or ""),
    }
    return PostingResult(text=text, html="".join(html_parts), status="ok" if text else "unavailable", meta=meta, updates=updates)


def _fetch_dayforce(url: str) -> PostingResult | None:
    p = urlparse(url)
    if "dayforcehcm.com" not in p.netloc.lower():
        return None
    try:
        r = requests.get(url, headers=BROWSER_HEADERS, timeout=10)
        soup = BeautifulSoup(r.text, "html.parser")
        tag = soup.find("script", id="__NEXT_DATA__")
        if not tag or not tag.string:
            return None
        nd = json.loads(tag.string)
    except Exception as e:
        return PostingResult(status="unavailable", error=f"Dayforce: {type(e).__name__}")
    content = _recursive_find(nd, "jobPostingContent")
    if not isinstance(content, dict):
        return None
    html = "".join(str(content.get(k) or "") for k in ("jobDescriptionHeader", "jobDescription", "jobDescriptionFooter"))
    text = html_to_text(html)
    if not text:
        return PostingResult(status="unavailable", error="Dayforce empty description")
    title = _recursive_find(nd, "jobTitle") or _recursive_find(nd, "title") or ""
    loc_raw = _recursive_find(nd, "jobLocation") or ""
    if isinstance(loc_raw, dict):
        loc_raw = ", ".join(str(v) for v in [loc_raw.get("city"), loc_raw.get("state")] if v)
    updates = {}
    if isinstance(loc_raw, str) and loc_raw:
        loc, prov = normalize_location(loc_raw)
        if loc:
            updates = {"primary_location": loc, "province": prov}
    meta = {"ats": "Dayforce", "title": str(title), "location": str(loc_raw or ""), "deadline": "", "req_id": ""}
    return PostingResult(text=text, html=html, status="ok", meta=meta, updates=updates)


def _fetch_linkedin(url: str) -> PostingResult | None:
    """Public LinkedIn job view page: description + status. No login or guest API needed."""
    p = urlparse(url)
    host = p.netloc.lower()
    if "linkedin.com" not in host or "/jobs/view" not in p.path:
        return None
    m = re.search(r"(\d{6,})", p.path) or re.search(r"(?:currentJobId|jobId)=(\d{6,})", p.query)
    if not m:
        return PostingResult(status="unavailable", error="Unrecognised LinkedIn URL")
    jid = m.group(1)
    target = f"https://www.linkedin.com/jobs/view/{jid}"
    try:
        r = requests.get(target, headers=BROWSER_HEADERS, timeout=10, allow_redirects=True)
        if r.status_code in (404, 410):
            return PostingResult(status="unavailable", error=f"LinkedIn HTTP {r.status_code}")
        if r.status_code == 429:
            return PostingResult(status="unavailable", error="LinkedIn HTTP 429 rate limited")
        if r.status_code != 200:
            return PostingResult(status="unavailable", error=f"LinkedIn HTTP {r.status_code}")
        soup = BeautifulSoup(r.text, "html.parser")
        page_text = soup.get_text(" ", strip=True)
        el = (soup.select_one(".show-more-less-html__markup") or soup.select_one(".jobs-description__content")
              or soup.select_one(".description__text") or soup.select_one(".jobs-box__html-content"))
        if not el:
            if looks_closed_text(page_text):
                return PostingResult(status="unavailable", error="LinkedIn posting closed", closed=True)
            return PostingResult(status="unavailable", error="LinkedIn description not found on page")
        for bad in el.select("script, style, noscript"):
            bad.decompose()
        html = el.decode_contents()
        text = html_to_text(html)
        if not text:
            return PostingResult(status="unavailable", error="LinkedIn empty description")
        title_el = soup.select_one(".top-card-layout__title") or soup.select_one("h1")
        title_text = clean_ws(title_el.get_text(" ", strip=True)) if title_el else ""
        meta = {"ats": "LinkedIn", "title": title_text, "location": "", "deadline": "", "req_id": jid}
        if looks_closed_text(text[:3500]) or looks_closed_text(page_text[:2500]):
            # "No longer accepting applications" is page chrome outside the description, so check page top too.
            return PostingResult(text=text, html=html, status="ok", meta=meta, error="LinkedIn posting closed", closed=True)
        return PostingResult(text=text, html=html, status="ok", meta=meta, updates={})
    except Exception as e:
        return PostingResult(status="unavailable", error=f"LinkedIn: {type(e).__name__}")


def _fetch_icims(url: str) -> PostingResult | None:
    p = urlparse(url)
    if "icims.com" not in p.netloc.lower():
        return None
    # iCIMS serves a lightweight server-rendered version when in_iframe=1.
    candidates = [url]
    if "in_iframe=1" not in url:
        candidates.append(url + ("&" if "?" in url else "?") + "in_iframe=1")
    last_err = ""
    for u in candidates:
        try:
            r = requests.get(u, headers=BROWSER_HEADERS, timeout=8)
            if r.status_code != 200:
                last_err = f"iCIMS HTTP {r.status_code}"
                continue
            soup = BeautifulSoup(r.text, "html.parser")
            el = (
                soup.select_one(".iCIMS_JobContent")
                or soup.select_one("#iCIMS_JobContent")
                or soup.select_one(".iCIMS_InfoMsg_Job")
                or soup.select_one("[class*=JobContent]")
            )
            if el:
                html = el.decode_contents()
                text = html_to_text(html)
                if len(text) > 80:
                    desc_el = soup.select_one(".iCIMS_InfoMsg_Job") or el
                    # Keep only description-ish text if the outer container includes nav noise.
                    desc_text = html_to_text(desc_el.decode_contents())
                    if len(desc_text) > 80:
                        text = desc_text
                    meta = {"ats": "iCIMS", "title": "", "location": "", "deadline": "", "req_id": ""}
                    return PostingResult(text=text, html=html, status="ok", meta=meta)
        except Exception as e:
            last_err = f"iCIMS: {type(e).__name__}"
    return PostingResult(status="unavailable", error=last_err or "iCIMS unavailable")


def _microdata_description(soup: BeautifulSoup) -> str:
    el = soup.select_one(".jobdescription") or soup.select_one("[itemprop='description']")
    if not el:
        # Broad fallback only for pages that declare JobPosting microdata.
        wrap = soup.find(attrs={"itemtype": re.compile("JobPosting", re.I)})
        if wrap:
            el = wrap.find(attrs={"itemprop": "description"}) or wrap
    if not el:
        return ""
    for bad in el.select("script, style, nav, footer, header, form, button"):
        bad.decompose()
    return el.decode_contents()


def _generic_fetch(url: str) -> PostingResult:
    try:
        r = requests.get(url, headers=BROWSER_HEADERS, timeout=10, allow_redirects=True)
    except Exception as e:
        return PostingResult(status="unavailable", error=f"Fetch failed: {type(e).__name__}")
    if r.status_code != 200:
        return PostingResult(status="unavailable", error=f"HTTP {r.status_code}")
    soup = BeautifulSoup(r.text, "html.parser")
    updates: dict[str, Any] = {}
    meta: dict[str, Any] = {"ats": "Employer site", "title": "", "location": "", "deadline": "", "req_id": ""}

    ld = _jsonld_jobposting(soup)
    if ld and ld.get("description"):
        html = str(ld.get("description"))
        text = html_to_text(html)
        if len(text) >= 40:
            loc_raw = _office_location(ld.get("jobLocation"))
            if loc_raw:
                loc, prov = normalize_location(loc_raw)
                if loc and loc != "Canada":
                    updates = {"primary_location": loc, "province": prov}
            posted = parse_date(ld.get("datePosted") or "")
            if posted:
                updates["posted_at"] = posted
            org = ld.get("hiringOrganization")
            org_name = org.get("name") if isinstance(org, dict) else (org if isinstance(org, str) else "")
            meta.update({
                "title": str(ld.get("title") or ""),
                "location": loc_raw,
                "deadline": parse_date(ld.get("validThrough") or "") or "",
                "organization": org_name or "",
            })
            wt = str(ld.get("jobLocationType") or "").lower()
            if "telecommute" in wt:
                updates["work_mode"] = "Remote"
            return PostingResult(text=text, html=html, status="ok", meta=meta, updates=updates)

    html = _microdata_description(soup)
    if html:
        # For microdata containers, strip obvious page chrome.
        text = html_to_text(html)
        if len(text) >= 60:
            title_el = soup.select_one(".jobTitle, [itemprop='title'], h1")
            loc_el = soup.select_one(".jobGeoLocation, [itemprop='jobLocation'], .jobLocation")
            loc_raw = clean_ws(loc_el.get_text(" ", strip=True)) if loc_el else ""
            if loc_raw:
                # Remove leading req id noise
                loc_clean = re.sub(r"^(?:Req(?:uisition)?\s*ID:?\s*\S+)\s*", "", loc_raw, flags=re.I)
                loc, prov = normalize_location(loc_clean)
                if loc and loc != "Canada":
                    updates = {"primary_location": loc, "province": prov}
            posted_el = soup.select_one("[itemprop='datePosted'], .jobDate")
            posted = parse_date(clean_ws(posted_el.get_text(" ", strip=True))) if posted_el else ""
            if posted:
                updates["posted_at"] = posted
            meta.update({
                "title": clean_ws(title_el.get_text(" ", strip=True)) if title_el else "",
                "location": loc_raw,
            })
            return PostingResult(text=text, html=html, status="ok", meta=meta, updates=updates)

    return PostingResult(status="unavailable", error="Posting content not found on page")


def fetch_posting(job: dict[str, Any]) -> PostingResult:
    """Try every suitable adapter for a job URL. Never raises."""
    url = job.get("url") or ""
    if not url:
        return PostingResult(status="unavailable", error="No URL")
    try:
        for adapter in (
            lambda: _fetch_workday(url),
            lambda: _fetch_greenhouse(url, job),
            lambda: _fetch_lever(url),
            lambda: _fetch_ashby(url),
            lambda: _fetch_smartrecruiters(url),
            lambda: _fetch_workable(url),
            lambda: _fetch_dayforce(url),
            lambda: _fetch_linkedin(url),
            lambda: _fetch_icims(url),
        ):
            res = adapter()
            if res is not None:
                if res.ok:
                    return res
                if res.closed:
                    return res
                # An explicit HTTP error from the recognised ATS (404/429/5xx) is final —
                # retrying the same URL through the generic scraper only burns timeouts.
                if re.search(r"HTTP \d{3}", res.error or ""):
                    return res
                # Unknown parse failure on a recognised host: one generic JSON-LD attempt.
                gen = _generic_fetch(url)
                if gen.ok:
                    gen.meta["fallback_from"] = res.error
                    return gen
                res.error = res.error or gen.error
                return res
        return _generic_fetch(url)
    except Exception as e:
        return PostingResult(status="unavailable", error=f"{type(e).__name__}: {e}")


def hydrate_job(job: dict[str, Any]) -> PostingResult:
    """Fetch if needed and persist to SQLite. Returns the result."""
    from . import db

    jid = job["id"]
    if job.get("description_status") == "ok" and job.get("description_text"):
        return PostingResult(
            text=job.get("description_text") or "", html=job.get("description_html") or "",
            status="ok", meta=job.get("description_meta") or {},
        )
    # Don't hammer a URL that failed moments ago; retry after 6 hours.
    fetched = job.get("description_fetched_at") or ""
    if job.get("description_status") in {"unavailable", "blocked"} and fetched:
        try:
            from datetime import timezone
            age = datetime.now(timezone.utc) - datetime.fromisoformat(fetched)
            if age.total_seconds() < 6 * 3600:
                return PostingResult(status=job.get("description_status") or "unavailable", error="Cached failure")
        except Exception:
            pass
    res = fetch_posting(job)
    err = (res.error or "").lower()
    closed_now = res.closed or (res.ok and looks_closed_text(res.text)) or any(
        k in err for k in ("http 404", "http 410", "posting closed", "linkedin posting closed")
    )
    if closed_now:
        res.closed = True
        db.set_job_validation(jid, "closed", res.error or "Posting says it is closed")
        if res.ok:
            # Keep the rendered text (useful if the detail panel is open) but flag it closed.
            db.save_description(jid, res.text, res.html, "ok", res.meta, res.updates)
        else:
            db.save_description(jid, "", "", "unavailable", res.meta, res.updates)
        return res
    status = "ok" if res.ok else "unavailable"
    updates = dict(res.updates or {})
    if res.ok:
        pay = extract_pay_from_text(res.text)
        if pay:
            updates["salary"] = pay
            updates["salary_source"] = "posting"
        db.set_job_validation(jid, "open", f"Live posting responded ({res.meta.get('ats') or 'employer site'})")
    else:
        # Failed fetch for a non-404 reason: mark as unknown so validation retries other roles first.
        db.set_job_validation(jid, "unknown", (res.error or "Could not load posting")[:200])
    db.save_description(jid, res.text, res.html, status, res.meta, updates)
    return res


def validate_posting(job: dict[str, Any]) -> tuple[str, str]:
    """Check whether a live posting is still open. Returns ('open'|'closed'|'unknown', note).

    Closed is only returned on strong evidence (ATS 404/410, explicit closed page
    text). Network errors, rate limits, bot walls and unparseable pages stay
    'unknown' so we never silently drop a live role because a site was flaky.
    """
    res = fetch_posting(job)
    err = (res.error or "").lower()
    if res.closed or (res.ok and looks_closed_text(res.text)):
        return "closed", (res.error or "Posting says it is no longer accepting applications")[:200]
    if res.ok:
        return "open", f"Live posting responded ({res.meta.get('ats') or 'employer site'})"
    closed_markers = ("http 404", "http 410", "document not found", "posting unavailable",
                      "linkedin posting closed", "posting closed", "no longer accepting")
    if any(k in err for k in closed_markers) or "job not found" in err:
        return "closed", (res.error or "Posting not found at employer URL")[:200]
    return "unknown", (res.error or "Could not verify automatically")[:200]


def validate_jobs(jobs: list[dict[str, Any]], max_workers: int = 10) -> dict[str, Any]:
    """Concurrently verify live postings and persist validation status in SQLite."""
    from . import db

    if not jobs:
        return {"checked": 0, "open": 0, "closed": 0, "unknown": 0, "closed_ids": []}
    summary: dict[str, Any] = {"checked": 0, "open": 0, "closed": 0, "unknown": 0, "closed_ids": []}
    lock = threading.Lock()

    def run_one(job: dict[str, Any]):
        try:
            # Fetch once, then use the same response for status + description + pay.
            res = fetch_posting(job)
            err = (res.error or "").lower()
            closed_now = res.closed or (res.ok and looks_closed_text(res.text))
            closed_markers = ("http 404", "http 410", "document not found", "posting unavailable",
                              "linkedin posting closed", "posting closed", "no longer accepting")
            if closed_now or any(k in err for k in closed_markers) or "job not found" in err:
                status, note = "closed", (res.error or "Posting is no longer accepting applications")[:200]
                db.set_job_validation(job["id"], status, note)
            elif res.ok:
                status, note = "open", f"Live posting responded ({res.meta.get('ats') or 'employer site'})"
                updates = dict(res.updates or {})
                pay = extract_pay_from_text(res.text)
                if pay:
                    updates["salary"] = pay
                    updates["salary_source"] = "posting"
                # Validating an open posting doubles as hydration: store the text + pay.
                db.save_description(job["id"], res.text, res.html, "ok", res.meta, updates)
                db.set_job_validation(job["id"], status, note)
            else:
                status, note = "unknown", (res.error or "Could not verify automatically")[:200]
                db.set_job_validation(job["id"], status, note)
        except Exception as e:
            status, note = "unknown", f"{type(e).__name__}"
            try:
                db.set_job_validation(job["id"], status, note)
            except Exception:
                pass
        with lock:
            summary["checked"] += 1
            summary[status] = summary.get(status, 0) + 1
            if status == "closed":
                summary["closed_ids"].append(job["id"])

    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as ex:
        futs = [ex.submit(run_one, j) for j in jobs]
        for fut in as_completed(futs):
            try:
                fut.result()
            except Exception:
                pass
    return summary


def hydrate_jobs(jobs: list[dict[str, Any]], max_workers: int = 8) -> int:
    """Concurrently fill posting content for jobs missing it. Returns number fetched."""
    todo = [j for j in jobs if not (j.get("description_status") == "ok" and j.get("description_text"))]
    if not todo:
        return 0
    ok = 0
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futs = {ex.submit(hydrate_job, j): j for j in todo}
        for fut in as_completed(futs):
            try:
                res = fut.result()
                if res.ok:
                    ok += 1
            except Exception:
                pass
    return ok
