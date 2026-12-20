"""Multi-candidate resume upload, extraction and personalized scoring.

Flow for an uploaded resume:
  validate file → extract text → LLM extracts a grounded structured profile
  → save candidate + resume locally → background LLM scoring of every active
  feed-eligible role → cached per-candidate scores power that candidate's feed.
"""
from __future__ import annotations

import hashlib
import io
import os
import re
import threading
import time
import uuid
import zipfile
from datetime import datetime, timezone
from typing import Any

from . import db, llm
from .profile import PROFILE_VERSION
from .textutil import clean_ws, content_hash, strip_accents

ALLOWED_EXTS = {".pdf", ".docx", ".txt", ".md"}
MIME_BY_EXT = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".md": "text/markdown",
}
MAX_RESUME_BYTES = 8 * 1024 * 1024
MIN_RESUME_CHARS = 80
CANDIDATE_PROMPT_VERSION = "generic-score-v1"

_THREADS: set[str] = set()
_RERUN: set[str] = set()
_LOCK = threading.Lock()


class CandidateError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# Resume file parsing
# ---------------------------------------------------------------------------

def safe_filename(name: str | None) -> str:
    base = os.path.basename((name or "").replace("\\", "/")).strip()
    base = re.sub(r"[^A-Za-z0-9 ._()\-]+", "_", base)
    base = re.sub(r"\s+", " ", base).strip(" .")
    if not base:
        base = "resume"
    return base[:120]


def _extract_pdf(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except Exception as e:  # pragma: no cover - dependency is in requirements.txt
        raise CandidateError(500, f"PDF support isn't installed ({e}). Run: pip install -r requirements.txt")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception:
                raise CandidateError(422, "This PDF is password-protected. Upload an unlocked PDF, DOCX or TXT.")
        pages = []
        for page in reader.pages:
            try:
                pages.append(page.extract_text() or "")
            except Exception:
                pages.append("")
        return "\n".join(pages)
    except CandidateError:
        raise
    except Exception as e:
        raise CandidateError(422, f"Couldn't read that PDF ({type(e).__name__}). Try exporting it again or upload DOCX/TXT.")


def _extract_docx(data: bytes) -> str:
    try:
        import docx  # python-docx
        document = docx.Document(io.BytesIO(data))
        parts: list[str] = []
        for p in document.paragraphs:
            if p.text and p.text.strip():
                parts.append(p.text.strip())
        for table in document.tables:
            for row in table.rows:
                cells = [clean_ws(c.text) for c in row.cells if clean_ws(c.text)]
                if cells:
                    parts.append(" | ".join(cells))
        return "\n".join(parts)
    except CandidateError:
        raise
    except (zipfile.BadZipFile, KeyError, ValueError) as e:
        raise CandidateError(422, "That DOCX file looks damaged or isn't a Word document. Try re-saving it or upload PDF/TXT.")
    except Exception as e:
        raise CandidateError(422, f"Couldn't read that DOCX ({type(e).__name__}). Try PDF or TXT.")


def _extract_plain(data: bytes) -> str:
    for enc in ("utf-8", "utf-16", "latin-1"):
        try:
            return data.decode(enc)
        except Exception:
            continue
    return data.decode("utf-8", errors="replace")


def extract_resume_text(data: bytes, filename: str) -> str:
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in ALLOWED_EXTS:
        raise CandidateError(400, "Unsupported file type. Upload a PDF, DOCX, TXT or MD resume.")
    if not data:
        raise CandidateError(400, "That file is empty. Pick a resume file to upload.")
    if len(data) > MAX_RESUME_BYTES:
        raise CandidateError(413, "That resume is over 8 MB. Please upload a smaller file.")
    if ext == ".pdf":
        raw = _extract_pdf(data)
    elif ext == ".docx":
        raw = _extract_docx(data)
    else:
        raw = _extract_plain(data)
    text = raw.replace("\x00", " ").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) < MIN_RESUME_CHARS:
        if ext == ".pdf":
            raise CandidateError(422, "This PDF appears to be image-only (scanned), so no text could be read. Upload a text-based PDF, DOCX or TXT.")
        raise CandidateError(422, "We couldn't read enough text from that resume. Upload a fuller PDF, DOCX or TXT.")
    return text


# ---------------------------------------------------------------------------
# Profile normalisation
# ---------------------------------------------------------------------------

def _s(value: Any, max_len: int = 240) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        value = ", ".join(str(x) for x in value if x is not None)
    if isinstance(value, dict):
        return ""
    return clean_ws(str(value))[:max_len]


def _str_list(value: Any, max_items: int = 20, max_len: int = 80, split_commas: bool = False) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        # Split newline/bullet lists; skills/coursework also split on commas.
        parts = re.split(r"[\n;•]+|,\s*" if split_commas else r"[\n;•]+", value)
    elif isinstance(value, (list, tuple)):
        parts = list(value)
    else:
        parts = [value]
    out: list[str] = []
    for p in parts:
        if isinstance(p, dict):
            p = p.get("name") or p.get("text") or p.get("title") or ""
        s = _s(p, max_len)
        if s and s not in out:
            out.append(s)
        if len(out) >= max_items:
            break
    return out


def _bullets(value: Any, max_items: int = 5, max_len: int = 220) -> list[str]:
    out: list[str] = []
    if isinstance(value, str):
        value = [x for x in re.split(r"[\n•]+", value) if x.strip()]
    if not isinstance(value, (list, tuple)):
        return out
    for b in value:
        s = _s(b, max_len).lstrip("-–—*• ").strip()
        if s:
            out.append(s)
        if len(out) >= max_items:
            break
    return out


def _initials(name: str) -> str:
    words = [w for w in re.split(r"[\s\-']+", strip_accents(name or "")) if w and re.search(r"[A-Za-z]", w)]
    if not words:
        return "?"
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][0] + words[-1][0]).upper()


def _clean_people(raw_list: Any, kind: str) -> list[dict]:
    out: list[dict] = []
    if not isinstance(raw_list, list):
        return out
    for item in raw_list[:8]:
        if isinstance(item, str):
            item = {"name": item} if kind == "projects" else {"company": item, "title": ""}
        if not isinstance(item, dict):
            continue
        if kind == "projects":
            name = _s(item.get("name") or item.get("title") or item.get("project"), 120)
            bullets = _bullets(item.get("bullets") or item.get("description") or item.get("highlights"), 4)
            if name or bullets:
                out.append({"name": name or "Project", "bullets": bullets})
        elif kind == "experience":
            company = _s(item.get("company") or item.get("organization") or item.get("employer"), 100)
            title = _s(item.get("title") or item.get("role") or item.get("position"), 100)
            location = _s(item.get("location"), 60)
            dates = _s(item.get("dates") or item.get("duration") or item.get("period"), 60)
            bullets = _bullets(item.get("bullets") or item.get("highlights") or item.get("description"), 5)
            if company or title or bullets:
                out.append({"company": company, "title": title, "location": location, "dates": dates, "bullets": bullets})
        else:  # leadership
            org = _s(item.get("org") or item.get("organization") or item.get("company"), 100)
            role = _s(item.get("role") or item.get("title") or item.get("position"), 100)
            dates = _s(item.get("dates") or item.get("duration") or item.get("period"), 60)
            bullets = _bullets(item.get("bullets") or item.get("highlights") or item.get("description"), 3)
            if org or role or bullets:
                out.append({"org": org, "role": role, "dates": dates, "bullets": bullets})
    return out


def normalize_profile(raw: dict, name_override: str = "", prefs: dict | None = None) -> dict:
    """Coerce an LLM extraction into the stable schema the UI and scorer expect."""
    raw = raw if isinstance(raw, dict) else {}
    prefs = prefs or {}

    raw_name = _s(raw.get("name"), 80)
    override = _s(name_override, 80)
    name = override or raw_name or "Candidate"
    if name.lower() in {"unknown", "candidate name", "n/a", "none"}:
        name = override or "Candidate"
    if raw_name and not override and (raw_name.isupper() or raw_name.islower()):
        name = " ".join(w.capitalize() if w.lower() not in {"de", "la", "van", "von", "der", "da"} else w for w in raw_name.split())

    edu_raw = raw.get("education") if isinstance(raw.get("education"), dict) else {}
    edu = {
        "school": _s(edu_raw.get("school") or edu_raw.get("university") or edu_raw.get("institution"), 120),
        "degree": _s(edu_raw.get("degree") or edu_raw.get("program"), 140),
        "location": _s(edu_raw.get("location"), 80),
        "expected_graduation": _s(edu_raw.get("expected_graduation") or edu_raw.get("graduation") or edu_raw.get("graduation_date"), 60),
        "major_gpa": _s(edu_raw.get("major_gpa"), 30),
        "cumulative_gpa": _s(edu_raw.get("cumulative_gpa") or edu_raw.get("gpa"), 30),
        "year": _s(edu_raw.get("year") or edu_raw.get("level"), 80),
        "coursework": _str_list(edu_raw.get("coursework") or edu_raw.get("courses"), 14, 60, split_commas=True),
        "awards": _str_list(edu_raw.get("awards") or edu_raw.get("honours"), 8, 160),
    }
    if not edu["school"] and not edu["degree"]:
        edu = {"school": "", "degree": "", "location": "", "expected_graduation": "", "major_gpa": "", "cumulative_gpa": "", "year": "", "coursework": [], "awards": []}

    raw_skills = raw.get("skills")
    skill_keys = ["programming", "statistics", "data", "software", "languages", "other"]
    if isinstance(raw_skills, dict):
        skills = {k: _str_list(raw_skills.get(k), 14, 60, split_commas=True) for k in skill_keys[:-1]}
        extra = []
        for k, v in raw_skills.items():
            if k not in skill_keys:
                extra.extend(_str_list(v, 12, 60, split_commas=True))
        extra.extend(_str_list(raw_skills.get("other"), 12, 60, split_commas=True))
        seen = set()
        skills["other"] = [x for x in extra if not (x in seen or seen.add(x))][:14]
    else:
        skills = {k: [] for k in skill_keys}
        skills["other"] = _str_list(raw_skills, 18, 60, split_commas=True)

    headline = _s(raw.get("headline"), 130)
    if not headline:
        bits = [b for b in [edu.get("degree"), edu.get("school")] if b]
        headline = " · ".join(bits) if bits else ("Candidate · " + (prefs.get("target_term") or "Summer 2027"))

    summary = _s(raw.get("summary"), 420)
    fit_notes = _s(raw.get("fit_notes") or raw.get("fit_summary"), 900)
    if not fit_notes:
        fit_notes = summary or f"{name} is an early-career candidate seeking a {prefs.get('target_term') or 'Summer 2027'} internship."

    github = _s(raw.get("github") or raw.get("website") or raw.get("portfolio"), 120)
    github = re.sub(r"^https?://(www\.)?", "", github).rstrip("/")
    return {
        "name": name,
        "initials": _initials(name),
        "headline": headline,
        "location": _s(raw.get("location"), 100),
        "email": _s(raw.get("email"), 120),
        "phone": _s(raw.get("phone"), 60),
        "github": github,
        "summary": summary,
        "education": edu,
        "skills": skills,
        "projects": _clean_people(raw.get("projects"), "projects"),
        "experience": _clean_people(raw.get("experience") or raw.get("work_experience"), "experience"),
        "leadership": _clean_people(raw.get("leadership") or raw.get("activities") or raw.get("extracurriculars"), "leadership"),
        "fit_notes": fit_notes,
        "target_term": prefs.get("target_term") or "Summer 2027",
        "work_authorization": "Canada",
    }


def build_profile_block(profile: dict, preferences: dict | None = None) -> str:
    """Compact, token-efficient candidate block for the scoring prompt."""
    p = profile if isinstance(profile, dict) else {}
    prefs = preferences or p.get("preferences") or {}
    name = p.get("name") or "Candidate"
    headline = p.get("headline") or ""
    location = p.get("location") or ""
    target = prefs.get("target_term") or p.get("target_term") or "Summer 2027"
    edu = p.get("education") if isinstance(p.get("education"), dict) else {}

    lines: list[str] = []
    intro = f"{name} — {headline}." if headline else f"{name}."
    if location:
        intro += f" Based in {location}."
    lines.append(intro)
    pref_bits = [f"Target: {target} internship/co-op."]
    if prefs.get("preferred_locations"):
        pref_bits.append(f"Preferred locations: {_s(prefs.get('preferred_locations'), 160)}.")
    if prefs.get("role_interests"):
        pref_bits.append(f"Roles they want: {_s(prefs.get('role_interests'), 200)}.")
    if prefs.get("notes"):
        pref_bits.append(f"Notes: {_s(prefs.get('notes'), 240)}.")
    pref_bits.append("Open to Canada-based roles; outside Canada only visa-sponsored roles are shown.")
    lines.append(" ".join(pref_bits))

    edu_bits = []
    if edu.get("degree"):
        edu_bits.append(edu["degree"])
    if edu.get("school"):
        edu_bits.append(f"at {edu['school']}" if edu_bits else edu["school"])
    if edu.get("year"):
        edu_bits.append(f"({edu['year']})")
    edu_line = " ".join(edu_bits)
    extra = []
    if edu.get("expected_graduation"):
        extra.append(f"Expected graduation: {edu['expected_graduation']}.")
    if edu.get("cumulative_gpa"):
        extra.append(f"GPA: {edu['cumulative_gpa']}.")
    elif edu.get("major_gpa"):
        extra.append(f"Major GPA: {edu['major_gpa']}.")
    if edu.get("coursework"):
        extra.append("Coursework: " + ", ".join(edu["coursework"][:8]) + ".")
    if edu_line or extra:
        lines.append(("Education: " + edu_line + ". " + " ".join(extra)).strip())

    skills = p.get("skills") if isinstance(p.get("skills"), dict) else {}
    labels = {
        "programming": "Programming/technical", "statistics": "Quantitative/analytical",
        "data": "Data", "software": "Software/tools", "languages": "Languages", "other": "Other",
    }
    skill_parts = []
    for key in ("programming", "statistics", "data", "software", "other", "languages"):
        vals = _str_list(skills.get(key), 12, 50)
        if vals:
            skill_parts.append(f"{labels[key]}: {', '.join(vals)}")
    if skill_parts:
        lines.append("Skills: " + "; ".join(skill_parts) + ".")

    projects = p.get("projects") if isinstance(p.get("projects"), list) else []
    if projects:
        chunks = []
        for pr in projects[:4]:
            if not isinstance(pr, dict):
                continue
            title = _s(pr.get("name"), 90)
            bs = _bullets(pr.get("bullets"), 2, 160)
            if title:
                chunks.append(title + (": " + " ".join(bs) if bs else ""))
        if chunks:
            block = " | ".join(chunks)
            lines.append("Projects: " + block[:900] + ("…" if len(block) > 900 else ""))

    experience = p.get("experience") if isinstance(p.get("experience"), list) else []
    if experience:
        chunks = []
        for ex in experience[:4]:
            if not isinstance(ex, dict):
                continue
            title = _s(ex.get("title"), 80)
            comp = _s(ex.get("company"), 80)
            dates = _s(ex.get("dates"), 40)
            bs = _bullets(ex.get("bullets"), 2, 150)
            head = ", ".join(x for x in [title, comp] if x)
            if head:
                chunks.append(head + (f" ({dates})" if dates else "") + (": " + " ".join(bs) if bs else ""))
        if chunks:
            block = " | ".join(chunks)
            lines.append("Experience: " + block[:1000] + ("…" if len(block) > 1000 else ""))

    leadership = p.get("leadership") if isinstance(p.get("leadership"), list) else []
    if leadership:
        chunks = []
        for ld in leadership[:2]:
            if not isinstance(ld, dict):
                continue
            role = _s(ld.get("role"), 70)
            org = _s(ld.get("org"), 70)
            head = " at ".join(x for x in [role, org] if x)
            bs = _bullets(ld.get("bullets"), 1, 130)
            if head:
                chunks.append(head + (": " + " ".join(bs) if bs else ""))
        if chunks:
            lines.append("Leadership: " + " | ".join(chunks)[:420] + ".")

    if p.get("fit_notes"):
        lines.append("Fit notes: " + _s(p.get("fit_notes"), 950))
    elif p.get("summary"):
        lines.append("Summary: " + _s(p.get("summary"), 600))
    return "\n".join(lines)


def build_candidate_system_prompt(candidate: dict) -> str:
    """Create the candidate-relative scoring system prompt from a full candidate dict."""
    profile = candidate.get("profile") or {}
    prefs = candidate.get("preferences") or profile.get("preferences") or {}
    name = candidate.get("name") or profile.get("name") or "the candidate"
    target = prefs.get("target_term") or "Summer 2027"
    block = build_profile_block(profile, prefs)
    return llm.build_generic_scoring_prompt(block, name, target)


# ---------------------------------------------------------------------------
# Candidate lifecycle
# ---------------------------------------------------------------------------

def create_from_upload(file_storage: Any, form: dict[str, str] | None = None) -> tuple[dict, bool]:
    """Validate + parse a resume upload, create a candidate, and enqueue scoring.

    Returns (public_candidate, existing). Raises CandidateError with a user-safe message.
    """
    form = form or {}
    if not llm.is_configured():
        raise CandidateError(503, "Personalized matching needs an LLM key. Add OPENROUTER_API_KEY to .env and restart Radar.")
    if file_storage is None:
        raise CandidateError(400, "Choose a resume file to upload.")
    filename = safe_filename(getattr(file_storage, "filename", "") or "resume")
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXTS:
        raise CandidateError(400, "Unsupported file type. Upload a PDF, DOCX, TXT or MD resume.")
    data = file_storage.read(MAX_RESUME_BYTES + 1)
    if not data:
        raise CandidateError(400, "That file is empty. Pick a resume file to upload.")
    if len(data) > MAX_RESUME_BYTES:
        raise CandidateError(413, "That resume is over 8 MB. Please upload a smaller file.")
    sha = hashlib.sha256(data).hexdigest()

    # Re-uploading the same resume just switches to the existing candidate instead of double-scoring.
    existing = db.find_candidate_by_resume_hash(sha)
    if existing:
        return existing, True

    text = extract_resume_text(data, filename)
    name_override = _s(form.get("name"), 80)
    role_interests = _s(form.get("role_interests"), 200)
    preferred_locations = _s(form.get("preferred_locations"), 160)
    notes = _s(form.get("notes"), 240)
    prefs = {
        "target_term": "Summer 2027",
        "role_interests": role_interests,
        "preferred_locations": preferred_locations,
        "notes": notes,
    }
    try:
        raw_profile = llm.extract_resume_profile(
            text, user_name=name_override, role_interests=role_interests,
            preferred_locations=preferred_locations, notes=notes,
        )
    except Exception as e:
        raise CandidateError(502, _friendly_llm_error(e, "We couldn't read that resume with the LLM"))
    profile = normalize_profile(raw_profile, name_override, prefs)
    profile["target_term"] = prefs["target_term"]
    profile["work_authorization"] = "Canada"
    profile["preferences"] = prefs
    if name_override:
        profile["name"] = name_override
        profile["initials"] = _initials(name_override)
    if not profile.get("fit_notes"):
        profile["fit_notes"] = profile.get("summary") or f"{profile['name']} is seeking a Summer 2027 internship."
    version = "cand-" + content_hash({"profile": profile, "prefs": prefs, "prompt": CANDIDATE_PROMPT_VERSION})[:12]

    cid = "cand-" + uuid.uuid4().hex[:12]
    os.makedirs(db.UPLOAD_DIR, exist_ok=True)
    rel_path = os.path.join("uploads", f"{cid}{ext}")
    abs_path = os.path.join(db.DATA_DIR, rel_path)
    with open(abs_path, "wb") as fh:
        fh.write(data)
    try:
        os.chmod(abs_path, 0o600)
    except Exception:
        pass

    try:
        cand = db.create_candidate({
            "id": cid, "name": profile["name"], "initials": profile["initials"],
            "headline": profile["headline"], "location": profile["location"], "email": profile["email"],
            "phone": profile["phone"], "github": profile["github"], "resume_filename": filename,
            "resume_path": rel_path, "resume_mime": MIME_BY_EXT.get(ext, "application/octet-stream"),
            "resume_size": len(data), "resume_sha256": sha, "profile": profile, "preferences": prefs,
            "scoring_total": db.count_scoreable_jobs(), "profile_version": version,
        })
    except Exception:
        try:
            os.remove(abs_path)
        except Exception:
            pass
        raise
    enqueue_scoring(cid)
    return cand, False


def delete_candidate(candidate_id: str) -> None:
    cand = db.get_candidate(candidate_id, include_profile=True)
    if not cand:
        raise CandidateError(404, "Candidate not found")
    if cand.get("is_default"):
        raise CandidateError(400, "The built-in demo profile can't be removed.")
    rel = cand.get("resume_path") or ""
    db.delete_candidate(candidate_id)
    # Only delete files Radar stored under data/uploads.
    if rel.startswith("uploads" + os.sep) or rel.startswith("uploads/"):
        abs_path = os.path.realpath(os.path.join(db.DATA_DIR, rel))
        upload_root = os.path.realpath(db.UPLOAD_DIR)
        if abs_path.startswith(upload_root + os.sep) and os.path.isfile(abs_path):
            try:
                os.remove(abs_path)
            except Exception:
                pass


def retry_candidate_scoring(candidate_id: str) -> dict:
    cand = db.get_candidate(candidate_id)
    if not cand:
        raise CandidateError(404, "Candidate not found")
    if cand.get("is_default"):
        return cand
    if not llm.is_configured():
        raise CandidateError(503, "Add OPENROUTER_API_KEY to .env and restart Radar, then retry.")
    db.update_candidate_scoring(
        candidate_id, scoring_status="pending", scoring_message="Queued to retry scoring…",
        scoring_total=db.count_scoreable_jobs(),
        scoring_scored=db.count_candidate_scores(candidate_id),
    )
    enqueue_scoring(candidate_id)
    return db.get_candidate(candidate_id) or cand


def _friendly_llm_error(exc: Exception, prefix: str = "The matching model ran into a problem") -> str:
    text = str(exc)
    low = text.lower()
    if "no llm api key" in low:
        return "No LLM API key is configured. Add OPENROUTER_API_KEY to .env and restart Radar."
    if "http 401" in low or "user not found" in low or "invalid api key" in low:
        return "The OpenRouter API key was rejected. Check OPENROUTER_API_KEY in .env."
    if "http 402" in low or "insufficient" in low or "credit" in low:
        return "OpenRouter reported insufficient credit for this request. Top up or change keys and retry."
    if "http 429" in low or "rate limit" in low:
        return "The LLM provider is rate-limiting requests right now. Wait a moment and retry."
    if "timeout" in low or "timed out" in low:
        return f"{prefix}: the request timed out. Check your connection and retry."
    short = re.sub(r"\s+", " ", text)[:170]
    return f"{prefix}: {short}" if short else f"{prefix}. Please retry."


# ---------------------------------------------------------------------------
# Background scoring worker
# ---------------------------------------------------------------------------

def enqueue_scoring(candidate_id: str) -> bool:
    """Start (or mark for another pass) a background scoring thread for a candidate."""
    cand = db.get_candidate(candidate_id)
    if not cand or cand.get("is_default"):
        # The built-in default profile is scored by the global sync pipeline with its tailored prompt.
        return False
    with _LOCK:
        if candidate_id in _THREADS:
            _RERUN.add(candidate_id)
            return True
        _THREADS.add(candidate_id)
    th = threading.Thread(target=_score_worker, args=(candidate_id,), name=f"score-{candidate_id[-6:]}", daemon=True)
    try:
        th.start()
    except Exception:
        with _LOCK:
            _THREADS.discard(candidate_id)
        raise
    return True


def _score_worker(candidate_id: str) -> None:
    try:
        cand = db.get_candidate(candidate_id, include_profile=True)
        if not cand:
            return
        if not llm.is_configured():
            raise llm.LLMError("No LLM API key configured")
        total_all = db.count_scoreable_jobs()
        db.update_candidate_scoring(
            candidate_id, scoring_status="scoring", scoring_started_at=utcnow(), scoring_finished_at=None,
            scoring_message=f"Reading your resume against {total_all} live roles…",
            scoring_total=total_all, scoring_scored=db.count_candidate_scores(candidate_id),
        )
        system_prompt = build_candidate_system_prompt(cand)
        for pass_no in range(2):
            missing = db.get_jobs_missing_candidate_scores(candidate_id)
            if not missing:
                break
            base_count = db.count_candidate_scores(candidate_id)

            def progress(done: int, batch_total: int, base_count: int = base_count, total_all: int = total_all):
                scored_now = min(base_count + done, total_all)
                db.update_candidate_scoring(
                    candidate_id, scoring_scored=scored_now, scoring_total=total_all,
                    scoring_message=f"Matching your resume to live roles… {scored_now}/{total_all}",
                )

            results, _usage = llm.score_jobs(
                missing, batch_size=12, workers=4, progress=progress, system_prompt=system_prompt,
            )
            if not results:
                raise llm.LLMError("The matching model didn't return scores for this batch")
            db.save_user_scores(candidate_id, results, llm.model_name(), cand.get("profile_version") or "")
            if pass_no == 0 and len(results) < len(missing):
                continue
        remaining = db.get_jobs_missing_candidate_scores(candidate_id)
        if remaining:
            raise llm.LLMError(f"The matching model didn't return scores for {len(remaining)} roles")
        total = db.count_scoreable_jobs()
        scored = db.count_candidate_scores(candidate_id)
        db.update_candidate_scoring(
            candidate_id, scoring_status="ready", scoring_message="Your matches are ready.",
            scoring_total=total, scoring_scored=scored, scoring_finished_at=utcnow(),
        )
    except Exception as e:
        db.update_candidate_scoring(
            candidate_id, scoring_status="failed", scoring_message=_friendly_llm_error(e, "We couldn't finish scoring your matches"),
            scoring_finished_at=utcnow(),
        )
    finally:
        rerun = False
        with _LOCK:
            _THREADS.discard(candidate_id)
            if candidate_id in _RERUN:
                _RERUN.discard(candidate_id)
                rerun = True
        if rerun:
            try:
                enqueue_scoring(candidate_id)
            except Exception:
                pass


def enqueue_missing_for_all(include_default: bool = False) -> None:
    """Queue scoring for any candidate with unscored active roles (e.g. after a sync adds jobs)."""
    if not llm.is_configured():
        return
    try:
        ids = db.candidates_with_missing_scores()
    except Exception:
        return
    for cid in ids:
        if cid == db.DEFAULT_CANDIDATE_ID and not include_default:
            continue
        cand = db.get_candidate(cid)
        if not cand:
            continue
        if cand.get("scoring_status") == "failed":
            continue
        if cand.get("is_default"):
            # The default profile is scored by the global pipeline; never run the generic worker for it.
            continue
        enqueue_scoring(cid)


def resume_pending() -> None:
    """On startup, resume interrupted scoring jobs and catch up any new roles."""
    try:
        for cand in db.list_candidates():
            if cand.get("is_default"):
                continue
            if cand.get("scoring_status") in {"pending", "scoring"}:
                enqueue_scoring(cand["id"])
    except Exception:
        pass
    enqueue_missing_for_all()
