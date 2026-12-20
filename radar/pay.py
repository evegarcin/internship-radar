"""Compensation parsing helpers.

We never invent pay. A listing shows either a real figure from the job board /
posting (normalised into a compact string like "$25–$30/hr" or "$65K–$75K/yr")
or "Pay not disclosed" when no figure is stated.
"""
from __future__ import annotations

import html
import re

from .textutil import clean_ws

_CUR = r"(?:CA\$|C\$|CAD\s*\$|USD\s*\$|US\$|\$|€|£)"
_NUM = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_RANGE_RE = re.compile(
    rf"(?P<c1>{_CUR})\s*(?P<a1>{_NUM})\s*(?P<k1>[kK])?\s*(?:[-–—]|\bto\b)\s*(?:(?P<c2>{_CUR})\s*)?(?P<a2>{_NUM})\s*(?P<k2>[kK])?"
)
_SINGLE_RE = re.compile(rf"(?P<c1>{_CUR})\s*(?P<a1>{_NUM})\s*(?P<k1>[kK])?")
_PERIOD_RE = re.compile(
    r"(?P<p>per\s+hour|/\s*(?:hr|hour)\b|hourly|taux\s+horaire|horaire|par\s+heure|"
    r"per\s+year|/\s*(?:yr|year)\b|annually|per\s+annum|annuel(?:lement)?|par\s+an|par\s+année|"
    r"per\s+month|/\s*(?:mo|month)\b|monthly|mensuel(?:lement)?|par\s+mois|"
    r"bi-?weekly|per\s+2\s*weeks?|per\s+week|/\s*(?:wk|week)\b|weekly|"
    r"per\s+day|/\s*day\b|daily|per\s+semester|/\s*(?:sem|term)\b)",
    re.I,
)
_CUE_RE = re.compile(
    r"(?:\b(salar(?:y|ies)|pay(?:\s+(?:range|rate|scale|band|information))?|compensation|wage|hourly\s+rate|"
    r"hourly\s+wage|hourly\s+compensation|base\s+pay|stipend|remuneration|rate\s+of\s+pay|pay\s+grade|pay\s+range|salary\s+range|"
    r"hiring\s+range|expected\s+(?:pay|salary)(?:\s+range)?|compensation\s+range)\b|"
    r"taux\s+horaire|salaire|rémunération|rémunération\s+horaire|par\s+heure|par\s+an|par\s+année)",
    re.I,
)
_MINMAX_RE = re.compile(
    rf"(?:minimum|min\.?)\s+(?:salary|pay|wage|compensation|rate)\s*:?\s*(?P<c1>{_CUR})?\s*(?P<a1>{_NUM})\s*(?P<k1>[kK])?"
    rf"(?:\s*(?:per\s+hour|/\s*(?:hr|hour)|hourly))?[\s;|,]+(?:maximum|max\.?)\s+(?:salary|pay|wage|compensation|rate)\s*:?\s*(?P<c2>{_CUR})?\s*(?P<a2>{_NUM})\s*(?P<k2>[kK])?"
    rf"(?:\s*(?:per\s+hour|/\s*(?:hr|hour)|hourly))?",
    re.I,
)
_NEG_RE = re.compile(
    r"\b(revenue|valuation|funding|raised|market\s+size|market|assets|portfolio|budget|tuition|scholarship|"
    r"award|prize|fee|fine|penalty|sales|cost|tax|insurance\s+premium|grants?|donation|billion|million|"
    r"billion|savings|contract\s+value|purchase|invoice|transaction|deal\s+value|enterprise\s+value|gmv|arr)\b",
    re.I,
)


def _period_code(match_text: str) -> str:
    t = (match_text or "").lower()
    if not t:
        return ""
    if re.search(r"hour|hourly|/\s*hr\b|horaire|heure", t):
        return "/hr"
    if re.search(r"year|yr|annum|annual|annuel|par\s+an|année", t):
        return "/yr"
    if re.search(r"month|/\s*mo\b|monthly|mois|mensuel", t):
        return "/mo"
    if re.search(r"bi-?weekly|per\s+2\s*weeks?", t):
        return "/2wk"
    if re.search(r"week|/\s*wk\b|weekly", t):
        return "/wk"
    if re.search(r"day|daily", t):
        return "/day"
    if re.search(r"semester|/\s*sem\b|/\s*term\b", t):
        return "/term"
    return ""


def _currency_code(raw: str) -> str:
    s = (raw or "").upper().replace(" ", "")
    if s in {"CA$", "C$", "CAD$"}:
        return "CA$"
    if s in {"USD$", "US$"}:
        return "US$"
    if s.startswith("CAD"):
        return "CA$"
    if s.startswith("USD"):
        return "US$"
    return raw.strip() or "$"


def _format_num(raw: str, k_flag: str | None, is_k_range: bool = False) -> str:
    try:
        val = float(raw.replace(",", ""))
    except Exception:
        return raw
    if k_flag:
        val = val * 1000
        is_k_range = True
    if k_flag or is_k_range or val >= 10000:
        # Large/annual figures are shown compactly: 34000 -> 34K, 57900 -> 57.9K, 123456 -> 123.5K.
        k = val / 1000
        txt = f"{k:.1f}".rstrip("0").rstrip(".")
        return f"{txt}K"
    if val == int(val):
        return f"{int(val):,}"
    # Preserve cents for hourly figures ($22.70, $17.50) — they look wrong otherwise.
    txt = f"{val:,.2f}"
    return txt


def _clean_pay_range_display(match: re.Match, period: str) -> str:
    c1 = _currency_code(match.group("c1"))
    c2 = _currency_code(match.group("c2")) if match.group("c2") else c1
    k1, k2 = match.group("k1"), match.group("k2")
    a1_raw, a2_raw = match.group("a1"), match.group("a2")
    try:
        v1 = float(a1_raw.replace(",", "")) * (1000 if k1 else 1)
        v2 = float(a2_raw.replace(",", "")) * (1000 if k2 else 1)
    except Exception:
        v1 = v2 = 0
    both_k = bool(k1 and k2)
    both_plain_large = (not k1 and not k2 and v1 >= 10000 and v2 >= 10000)
    if both_k or (k1 and not k2 and v2 >= 1000):
        a1 = _format_num(a1_raw, "k")
        # If second has no K but is clearly the same K scale (e.g. "$60K - 80,000")
        a2 = _format_num(a2_raw, "k" if (k2 or not k2) and v2 >= 1000 else None)
        if not re.search(r"[Kk]", a2) and v2 >= 1000:
            a2 = f"{int(round(v2 / 1000))}K"
    elif both_plain_large:
        # Big annual figures: compact to K only when both are exact multiples of 1,000.
        if v1 % 1000 == 0 and v2 % 1000 == 0:
            a1, a2 = f"{int(v1 / 1000)}K", f"{int(v2 / 1000)}K"
        else:
            a1, a2 = _format_num(a1_raw, None), _format_num(a2_raw, None)
    elif v1 < 1000 and v2 < 1000:
        a1, a2 = _format_num(a1_raw, None), _format_num(a2_raw, None)
    else:
        a1, a2 = _format_num(a1_raw, None), _format_num(a2_raw, None)
    cur2 = "" if c2 == c1 else f"{c2}"
    return f"{c1}{a1}–{cur2}{a2}{period}"


def _infer_period(amount_hi: float, period: str, context: str) -> str:
    if period:
        return period
    low = (context or "").lower()
    if amount_hi >= 10000:
        return "/yr"
    if amount_hi <= 300:
        # Small figures near a pay cue (e.g. "Hiring Range: $25 - $28", "expected pay range $24.19 - $32.90")
        # are hourly intern rates. Without a cue they stay unlabelled.
        if re.search(r"hour|hourly|/\s*hr|horaire|heure|wage|taux|salaire|rémun|hiring\s+range|pay\s+range|expected\s+(?:pay|salary)|salary\s+range|compensation|pay\b|salary", low):
            return "/hr"
        return ""
    if 500 <= amount_hi <= 15000 and re.search(r"month|monthly|/\s*mo", low):
        return "/mo"
    return ""


def _score_candidate(line: str, start: int, end: int, period: str, is_range: bool, has_k: bool) -> float:
    window_before = line[max(0, start - 90):start]
    window_after = line[end:end + 65]
    window = window_before + " " + window_after
    score = 0.0
    if period:
        score += 3.2
    if _CUE_RE.search(window):
        score += 2.4
    if re.search(r"\b(salary|pay range|pay scale|compensation|hourly rate|base pay|wage)\b", window_before, re.I):
        score += 1.5
    if is_range:
        score += 0.8
    if has_k:
        score += 0.5
    # Penalise financial/business figures that are not compensation.
    near = line[max(0, start - 55):min(len(line), end + 45)]
    if _NEG_RE.search(near):
        score -= 4.5
    if re.search(r"\b(revenue|valuation|funding|raised|market|budget|tuition|scholarship|prize|fee|fine|sales|cost|tax|billion|million|assets|gmv|arr|invoice|purchase)\b", window, re.I):
        score -= 3.0
    # A bare number without currency cue or pay cue is not compensation.
    if not period and not _CUE_RE.search(window):
        score -= 2.5
    # A single amount without a period or strong cue is weak.
    if not is_range and not period and not re.search(r"\b(salary|pay|compensation|wage|stipend|rate)\b", window, re.I):
        score -= 2.0
    # "per hour" directly after amount is the strongest signal.
    if period and re.match(r"\s*(?:/\s*(?:hr|hour|yr|year|mo|month|wk|week|day)\b|per\s+(?:hour|year|month|week|day|annum))", line[end:end + 38], re.I):
        score += 2.0
    return score


def extract_pay_from_text(text: str) -> str:
    """Best-effort extraction of a single compensation string from posting text.

    Returns e.g. "$22.70–$30.60/hr", "$65K–$75K/yr", "€40K–€50K/yr", or "" when
    nothing trustworthy is found. Conservative by design: unrelated dollar
    figures (revenue, funding, awards, market size) are rejected.
    """
    if not text:
        return ""
    raw = html.unescape(str(text)).replace("\xa0", " ").replace("–", "–").replace("—", "-")
    # "CAD 60,000 per year" → "CA$60,000 per year"; same for USD, so the range/single regexes can see it.
    raw = re.sub(r"\bCAD\s*\$?\s*(?=\d)", "CA$", raw, flags=re.I)
    raw = re.sub(r"\bUSD\s*\$?\s*(?=\d)", "US$", raw, flags=re.I)
    candidates: list[tuple[float, str]] = []
    seen_spans: set[tuple[int, int]] = set()

    # Explicit Minimum/Maximum blocks on consecutive lines (common in US/Canadian ATS templates).
    for mm in _MINMAX_RE.finditer(raw):
        try:
            k1, k2 = mm.group("k1"), mm.group("k2")
            v1 = float(mm.group("a1").replace(",", "")) * (1000 if k1 else 1)
            v2 = float(mm.group("a2").replace(",", "")) * (1000 if k2 else 1)
        except Exception:
            continue
        lo, hi = min(v1, v2), max(v1, v2)
        if hi < 5 or hi > 2_000_000:
            continue
        c1 = _currency_code(mm.group("c1") or "$")
        c2 = _currency_code(mm.group("c2") or mm.group("c1") or "$")
        win = raw[max(0, mm.start() - 80):mm.end() + 80].lower()
        if re.search(r"hour|horaire|/\s*hr|par\s+heure", win):
            period = "/hr"
        elif hi >= 1000:
            period = "/yr"
        else:
            period = ""
        if period not in {"/hr", "/yr"}:
            continue
        try:
            a1 = _format_num(mm.group("a1"), k1)
            a2 = _format_num(mm.group("a2"), k2)
        except Exception:
            continue
        if c1 == c2:
            candidates.append((12.0, f"{c1}{a1}–{a2}{period}"[:56]))
        else:
            candidates.append((12.0, f"{c1}{a1}–{c2}{a2}{period}"[:56]))

    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in raw.replace("\r", "\n").split("\n")]
    # "$25/hour - $30/hour" or "$25 per hour to $30 per hour" → "$25 - $30/hour" for range matching.
    repeat_period = re.compile(
        r"\s*(?:/\s*(?:hr|hour|yr|year|mo|month|wk|week)\b|per\s+(?:hour|year|month|week))\s*(?:[-–—]|\bto\b)\s*", re.I
    )
    # Only true period words on a neighbouring line (e.g. "Hourly Rate:" / "Annual salary:") imply a period.
    pay_period_before = re.compile(r"\b(?:hourly|annual|annually|monthly|weekly|biweekly|per\s+hour|per\s+year|per\s+month|taux\s+horaire|horaire)\b", re.I)

    for idx, line in enumerate(lines):
        if len(line) < 3 or len(line) > 900:
            continue
        prev_line = lines[idx - 1] if idx > 0 else ""
        next_line = lines[idx + 1] if idx + 1 < len(lines) else ""
        # Normalise repeated periods on both sides / repeated currency before range matching.
        rline = repeat_period.sub(" - ", line)
        # "$25/hour - $30/hour" → also drop a second currency marker if a period sits between them.
        rline = re.sub(
            rf"({_CUR}\s*\d[\d,.]*\s*[kK]?)\s*(?:/\s*(?:hr|hour|yr|year|mo|month)\b|per\s+(?:hour|year|month))\s*(?:[-–—]|\bto\b)\s*{_CUR}\s*",
            r"\1 - ", rline, flags=re.I,
        )

        # ---- ranges on this line ----
        for m in _RANGE_RE.finditer(rline):
            if re.match(r"\s*(?:trillion|billion|million)\b", rline[m.end():m.end() + 16], re.I):
                continue
            try:
                k1, k2 = m.group("k1"), m.group("k2")
                v1 = float(m.group("a1").replace(",", "")) * (1000 if k1 else 1)
                v2 = float(m.group("a2").replace(",", "")) * (1000 if k2 else 1)
            except Exception:
                continue
            lo, hi = min(v1, v2), max(v1, v2)
            if hi < 5 or hi > 2_000_000 or lo == 0:
                continue
            # Period can follow the range, sit elsewhere on the line, or be announced on the previous/next line.
            after = rline[m.end():m.end() + 60]
            pm = (_PERIOD_RE.search(after) or _PERIOD_RE.search(rline[max(0, m.start() - 55):m.start()])
                  or _PERIOD_RE.search(line[max(0, m.start() - 55):m.start()]))
            period = _period_code(pm.group("p")) if pm else ""
            if not period and pay_period_before.search(prev_line[-70:] + " " + next_line[:50]):
                period = _period_code(prev_line[-70:] + " " + next_line[:50])
            context = prev_line[-110:] + " " + rline[max(0, m.start() - 110):min(len(rline), m.end() + 90)] + " " + next_line[:60]
            period = _infer_period(hi, period, context)
            if not period:
                if not _CUE_RE.search(context):
                    continue
                if k1 or k2:
                    period = "/yr"
                else:
                    continue
            if period == "/yr" and hi < 1000:
                continue  # no plausible annual salary is under $1,000
            score = _score_candidate(rline, m.start(), m.end(), period, True, bool(k1 or k2))
            # Context cues from neighbouring lines (e.g. "Hourly Rate:" on its own line).
            if _CUE_RE.search(prev_line[-80:] + " " + next_line[:50]):
                score += 1.4
            if score < 2.2:
                continue
            # Preserve original currency marker if the second side relied on "$25/hour - $30/hour".
            candidates.append((score, _clean_pay_range_display(m, period)))

        # ---- single amounts on this line (with their own period close by) ----
        for m in _SINGLE_RE.finditer(line):
            tail = line[m.end():m.end() + 14]
            if re.match(r"\s*(?:[-–—]|\bto\b)\s*(?:CA\$|C\$|CAD\s*\$|USD\s*\$|US\$|\$)?\s*\d", tail, re.I):
                continue  # first half of a range
            if re.match(r"\s*(?:trillion|billion|million)\b", line[m.end():m.end() + 16], re.I):
                continue  # market size / funding figures, not pay
            after = line[m.end():m.end() + 60]
            pm = _PERIOD_RE.search(after)
            if not pm:
                # Allow e.g. "Hourly rate:\n$20.50" if the previous line names the period.
                if pay_period_before.search(prev_line[-70:]):
                    pm = pay_period_before.search(prev_line[-70:])
            if not pm:
                continue
            period = _period_code(pm.group("p") if "p" in pm.groupdict() else pm.group(0))
            try:
                k1 = m.group("k1")
                v1 = float(m.group("a1").replace(",", "")) * (1000 if k1 else 1)
            except Exception:
                continue
            if v1 < 5 or v1 > 2_000_000:
                continue
            window = line[max(0, m.start() - 95):min(len(line), m.end() + 80)]
            ext_window = prev_line[-80:] + " " + window + " " + next_line[:50]
            if not period:
                period = _infer_period(v1, "", ext_window)
            if not period:
                continue
            if period == "/yr" and v1 < 1000:
                continue
            if _NEG_RE.search(window) and not _CUE_RE.search(ext_window):
                continue
            score = _score_candidate(line, m.start(), m.end(), period, False, bool(k1))
            if _CUE_RE.search(prev_line[-80:]) or _CUE_RE.search(next_line[:50]):
                score += 1.2
            if score < 2.6:
                continue
            cur = _currency_code(m.group("c1"))
            num = _format_num(m.group("a1"), k1)
            candidates.append((score, f"{cur}{num}{period}"))

    if not candidates:
        return ""
    candidates.sort(key=lambda x: -x[0])
    return candidates[0][1][:56]


def normalize_listing_pay(raw: str | None) -> str:
    """Normalise a pay string that a job board/listing already provided."""
    if not raw:
        return ""
    s = clean_ws(html.unescape(str(raw)))
    s = re.sub(r"\s*/\s*", "/", s)
    s = s.replace("–", "–").replace("—", "–").strip(" ,;|")
    if not s or not re.search(r"\d", s):
        return ""
    # Ignore obvious non-pay values.
    if re.fullmatch(r"(?i)n/?a|none|not\s+(?:listed|stated|disclosed|specified)|competitive|depends|unknown|unpaid", s):
        return ""
    s = re.sub(r"\b(?:per|an?)\s+hour\b", "/hr", s, flags=re.I)
    s = re.sub(r"\b(?:per|an?)\s+year\b|\bper\s+annum\b|\bannually\b", "/yr", s, flags=re.I)
    s = re.sub(r"\bper\s+month\b|\bmonthly\b", "/mo", s, flags=re.I)
    s = re.sub(r"\bper\s+week\b|\bweekly\b", "/wk", s, flags=re.I)
    # "CA$42,900.00 - CA$56,550.00" -> "CA$42,900–$56,550"
    m = _RANGE_RE.search(s)
    if m:
        after = s[m.end():m.end() + 35]
        pm = _PERIOD_RE.search(after) or _PERIOD_RE.search(s)
        period = _period_code(pm.group("p")) if pm else ""
        try:
            k1, k2 = m.group("k1"), m.group("k2")
            v1 = float(m.group("a1").replace(",", "")) * (1000 if k1 else 1)
            v2 = float(m.group("a2").replace(",", "")) * (1000 if k2 else 1)
            hi = max(v1, v2)
            period = _infer_period(hi, period, s)
            pipe = re.search(r"\|\s*(\$|CA\$|C\$|USD|CAD)", s[m.end():])
            if pipe and not period and hi < 200:
                period = "/hr"  # Litespace-style "CA$22–30 | hourly" handled by pipe
            display = _clean_pay_range_display(m, period)
            # Keep extra qualifiers like "plus bonus" only if short and meaningful.
            return display[:56]
        except Exception:
            pass
    # Single amount with a period.
    periods = [_period_code(x.group("p")) for x in _PERIOD_RE.finditer(s)]
    period = periods[0] if periods else ""
    m1 = _SINGLE_RE.search(s)
    if m1:
        try:
            k1 = m1.group("k1")
            v = float(m1.group("a1").replace(",", "")) * (1000 if k1 else 1)
            if v >= 5:
                period = _infer_period(v, period, s)
                return f"{_currency_code(m1.group('c1'))}{_format_num(m1.group('a1'), k1)}{period}"[:56]
        except Exception:
            pass
    # Unknown textual pay (e.g. "Competitive", "Unpaid"): drop unless numeric.
    return ""
