"""SQLite persistence. One file, no server, WAL mode for concurrent reads while syncing."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterable

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
DB_PATH = os.environ.get("RADAR_DB_PATH", os.path.join(DATA_DIR, "radar.db"))
DEFAULT_CANDIDATE_ID = "default"

# Explicit job columns for candidate feeds (legacy jobs.match_score* columns are excluded;
# per-candidate scores come from user_scores instead).
_FEED_JOB_COLS = (
    "id", "source", "source_id", "company", "title", "url", "canonical_url", "locations",
    "primary_location", "province", "country", "work_mode", "terms", "lengths", "languages", "majors",
    "field", "category", "salary", "salary_source", "posted_at", "advanced_degree", "first_seen_at", "last_seen_at",
    "active", "description_text", "description_html", "description_status", "description_fetched_at",
    "description_meta", "sponsorship", "visa_evidence", "eligibility", "eligibility_note",
    "validation_status", "validated_at", "validation_note", "raw",
)
_FEED_JOB_SELECT = ", ".join(f"j.{c}" for c in _FEED_JOB_COLS)


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def _loads(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except Exception:
        return default


# SQLite's unix VFS can deadlock when several Python threads open and close the
# same database file at once (e.g. the validation/hydration worker pools talking
# to SQLite while Flask request threads are also polling). All access in this
# single-user local app goes through db(), so serialising it with one re-entrant
# lock keeps SQLite single-threaded and eliminates that class of hang.
_DB_LOCK = threading.RLock()


def get_conn() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout=30000")
    con.execute("PRAGMA synchronous=NORMAL")
    con.execute("PRAGMA foreign_keys=ON")
    return con


@contextmanager
def db():
    with _DB_LOCK:
        con = get_conn()
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    source_id TEXT,
    company TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    canonical_url TEXT,
    locations TEXT DEFAULT '[]',
    primary_location TEXT,
    province TEXT,
    country TEXT DEFAULT 'CA',
    work_mode TEXT,
    terms TEXT DEFAULT '[]',
    lengths TEXT DEFAULT '[]',
    languages TEXT DEFAULT '[]',
    majors TEXT DEFAULT '[]',
    field TEXT,
    category TEXT,
    salary TEXT,
    salary_source TEXT DEFAULT '',
    posted_at TEXT,
    advanced_degree INTEGER DEFAULT 0,
    first_seen_at TEXT,
    last_seen_at TEXT,
    active INTEGER DEFAULT 1,
    content_hash TEXT,
    description_text TEXT,
    description_html TEXT,
    description_status TEXT DEFAULT 'pending',
    description_fetched_at TEXT,
    description_meta TEXT,
    match_score INTEGER,
    llm_category TEXT,
    llm_reason TEXT,
    llm_strengths TEXT,
    llm_gaps TEXT,
    llm_model TEXT,
    scored_at TEXT,
    summer_term TEXT,
    sponsorship TEXT DEFAULT 'not_needed',
    visa_evidence TEXT,
    eligibility TEXT DEFAULT 'eligible',
    eligibility_note TEXT,
    validation_status TEXT DEFAULT 'unchecked',
    validated_at TEXT,
    validation_note TEXT,
    raw TEXT
);
CREATE INDEX IF NOT EXISTS idx_jobs_active ON jobs(active);
CREATE INDEX IF NOT EXISTS idx_jobs_score ON jobs(match_score);
CREATE INDEX IF NOT EXISTS idx_jobs_source ON jobs(source);

CREATE TABLE IF NOT EXISTS job_sources (
    job_id TEXT NOT NULL,
    source TEXT NOT NULL,
    source_id TEXT,
    last_seen_at TEXT,
    active INTEGER DEFAULT 1,
    PRIMARY KEY (job_id, source)
);

CREATE TABLE IF NOT EXISTS candidates (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    initials TEXT,
    headline TEXT,
    location TEXT,
    email TEXT,
    phone TEXT,
    github TEXT,
    resume_filename TEXT,
    resume_path TEXT,
    resume_mime TEXT,
    resume_size INTEGER DEFAULT 0,
    resume_sha256 TEXT,
    profile_json TEXT DEFAULT '{}',
    preferences_json TEXT DEFAULT '{}',
    source TEXT DEFAULT 'upload',
    is_default INTEGER DEFAULT 0,
    scoring_status TEXT DEFAULT 'pending',
    scoring_message TEXT,
    scoring_total INTEGER DEFAULT 0,
    scoring_scored INTEGER DEFAULT 0,
    scoring_started_at TEXT,
    scoring_finished_at TEXT,
    profile_version TEXT,
    created_at TEXT,
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_candidates_default ON candidates(is_default);
CREATE INDEX IF NOT EXISTS idx_candidates_sha ON candidates(resume_sha256);

CREATE TABLE IF NOT EXISTS user_scores (
    candidate_id TEXT NOT NULL,
    job_id TEXT NOT NULL,
    match_score INTEGER,
    llm_category TEXT,
    llm_reason TEXT,
    llm_strengths TEXT,
    llm_gaps TEXT,
    llm_model TEXT,
    scored_at TEXT,
    summer_term TEXT,
    PRIMARY KEY (candidate_id, job_id)
);
CREATE INDEX IF NOT EXISTS idx_user_scores_candidate ON user_scores(candidate_id);

CREATE TABLE IF NOT EXISTS candidate_job_state (
    candidate_id TEXT NOT NULL,
    job_id TEXT NOT NULL,
    saved INTEGER DEFAULT 0,
    applied INTEGER DEFAULT 0,
    updated_at TEXT,
    PRIMARY KEY (candidate_id, job_id)
);

CREATE TABLE IF NOT EXISTS sync_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    added INTEGER DEFAULT 0,
    updated INTEGER DEFAULT 0,
    scored INTEGER DEFAULT 0,
    hydrated INTEGER DEFAULT 0,
    errors TEXT DEFAULT '[]',
    details TEXT DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS visa_checks (
    source TEXT NOT NULL,
    source_id TEXT NOT NULL,
    job_id TEXT,
    checked_at TEXT NOT NULL,
    status TEXT,
    employer_url TEXT,
    evidence TEXT,
    reason TEXT,
    raw TEXT,
    PRIMARY KEY (source, source_id)
);
"""


def _ensure_job_columns(con: sqlite3.Connection) -> None:
    """Forward-migrate databases created before pay/validation columns existed."""
    have = {r["name"] for r in con.execute("PRAGMA table_info(jobs)").fetchall()}
    additions = {
        "salary_source": "TEXT DEFAULT ''",
        "validation_status": "TEXT DEFAULT 'unchecked'",
        "validated_at": "TEXT",
        "validation_note": "TEXT",
    }
    for col, ddl in additions.items():
        if col not in have:
            con.execute(f"ALTER TABLE jobs ADD COLUMN {col} {ddl}")


def init_db() -> None:
    with db() as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(SCHEMA)
        _ensure_job_columns(con)
        _migrate_default_candidate_id(con)
        _ensure_default_candidate(con)


def _migrate_default_candidate_id(con: sqlite3.Connection) -> None:
    """Upgrade older local databases whose built-in candidate used a different id."""
    row = con.execute("SELECT id FROM candidates WHERE is_default=1 LIMIT 1").fetchone()
    if not row or row["id"] == DEFAULT_CANDIDATE_ID:
        return
    old = row["id"]
    if con.execute("SELECT 1 FROM candidates WHERE id=?", (DEFAULT_CANDIDATE_ID,)).fetchone():
        return
    con.execute("UPDATE candidates SET id=?, updated_at=? WHERE id=?", (DEFAULT_CANDIDATE_ID, utcnow(), old))
    con.execute("UPDATE user_scores SET candidate_id=? WHERE candidate_id=?", (DEFAULT_CANDIDATE_ID, old))
    con.execute("UPDATE candidate_job_state SET candidate_id=? WHERE candidate_id=?", (DEFAULT_CANDIDATE_ID, old))


def _ensure_default_candidate(con: sqlite3.Connection) -> None:
    """Seed the generic demo candidate once and keep its scores in sync with the legacy
    jobs score columns (used as the global/default scoring cache)."""
    from .profile import PROFILE, PROFILE_VERSION, short_summary

    now = utcnow()
    existing = con.execute("SELECT id FROM candidates WHERE id=?", (DEFAULT_CANDIDATE_ID,)).fetchone()
    if existing is None:
        profile = short_summary()
        profile["target_term"] = PROFILE["target_term"]
        profile["target_term_short"] = PROFILE["target_term_short"]
        profile["work_authorization"] = PROFILE["work_authorization"]
        prefs = {
            "target_term": PROFILE["target_term"],
            "role_interests": "",
            "preferred_locations": "Canada",
            "notes": "Visa sponsorship required outside Canada; U.S.-citizenship-only roles excluded.",
        }
        con.execute(
            """INSERT INTO candidates (
                id, name, initials, headline, location, email, phone, github,
                resume_filename, resume_path, resume_mime, resume_size, profile_json, preferences_json,
                source, is_default, scoring_status, scoring_message, scoring_total, scoring_scored,
                scoring_finished_at, profile_version, created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                DEFAULT_CANDIDATE_ID, PROFILE["name"], PROFILE["initials"],
                str(PROFILE["headline"]).replace("Demo University '28", "Demo '28"),
                PROFILE["location"], PROFILE["email"], PROFILE["phone"], PROFILE["github"],
                "", "", "", 0, _json(profile), _json(prefs),
                "seed", 1, "ready", "Built-in generic demo profile. Upload a resume for personalized matches.",
                0, 0, now, PROFILE_VERSION, now, now,
            ),
        )
    # Sync any legacy scores (including newly scored jobs) into the default candidate's per-user scores.
    con.execute(
        """INSERT OR IGNORE INTO user_scores
           (candidate_id, job_id, match_score, llm_category, llm_reason, llm_strengths, llm_gaps,
            llm_model, scored_at, summer_term)
           SELECT ?, id, match_score, llm_category, llm_reason, llm_strengths, llm_gaps,
                  llm_model, scored_at, summer_term
           FROM jobs
           WHERE active=1 AND scored_at IS NOT NULL AND match_score IS NOT NULL
             AND (country='CA' OR (sponsorship='confirmed' AND eligibility='eligible')) AND COALESCE(validation_status,'unchecked') <> 'closed'""",
        (DEFAULT_CANDIDATE_ID,),
    )
    # Keep progress counters meaningful for the seeded candidate.
    total = con.execute(
        "SELECT COUNT(*) c FROM jobs WHERE active=1 AND (country='CA' OR (sponsorship='confirmed' AND eligibility='eligible')) AND COALESCE(validation_status,'unchecked') <> 'closed'"
    ).fetchone()["c"]
    scored = con.execute(
        """SELECT COUNT(*) c FROM user_scores us JOIN jobs j ON j.id=us.job_id
           WHERE us.candidate_id=? AND j.active=1
             AND (j.country='CA' OR (j.sponsorship='confirmed' AND j.eligibility='eligible'))
             AND COALESCE(j.validation_status,'unchecked') <> 'closed'""",
        (DEFAULT_CANDIDATE_ID,),
    ).fetchone()["c"]
    con.execute(
        "UPDATE candidates SET scoring_total=?, scoring_scored=? WHERE id=? AND is_default=1",
        (total, scored, DEFAULT_CANDIDATE_ID),
    )


def set_meta(key: str, value: Any) -> None:
    with db() as con:
        con.execute(
            "INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, _json(value)),
        )


def get_meta(key: str, default: Any = None) -> Any:
    with db() as con:
        row = con.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return _loads(row["value"], default) if row else default


def get_all_meta() -> dict:
    with db() as con:
        rows = con.execute("SELECT key, value FROM meta").fetchall()
    return {r["key"]: _loads(r["value"], None) for r in rows}


# ---------------------------------------------------------------------------
# Ingestion
# ---------------------------------------------------------------------------

JOB_CONTENT_FIELDS = (
    "company", "title", "locations", "country", "terms", "lengths", "field",
    "category", "work_mode", "advanced_degree", "salary", "salary_source",
)


def job_content_hash(job: dict[str, Any]) -> str:
    from .textutil import content_hash

    payload = {k: job.get(k) for k in JOB_CONTENT_FIELDS}
    payload["locations"] = job.get("locations") or []
    return content_hash(payload)


SOURCE_PRIORITY = {"coawp": 0, "dreamwork": 1, "simplify": 2, "aplyr": 3}


def upsert_jobs(jobs: Iterable[dict[str, Any]], source: str) -> tuple[list[str], int]:
    """Insert new jobs / update changed ones. Returns (new_job_ids, updated_count).

    When trackers point at the same canonical posting, the higher-priority source
    (coawp > dreamwork > simplify) owns the canonical metadata. Lower-priority
    duplicates are still recorded in job_sources so the role stays alive if the
    primary tracker drops it, but they never flip-flop titles/locations each sync.
    """
    now = utcnow()
    new_ids: list[str] = []
    updated = 0
    with db() as con:
        for job in jobs:
            jid = job["id"]
            chash = job_content_hash(job)
            existing = con.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
            if existing is not None and SOURCE_PRIORITY.get(source, 9) > SOURCE_PRIORITY.get(existing["source"], 9):
                # Lower-priority tracker duplicate: no field changes, no re-score.
                con.execute(
                    "UPDATE jobs SET last_seen_at=?, active=1, posted_at=COALESCE(NULLIF(posted_at,''), ?) WHERE id=?",
                    (now, job.get("posted_at", ""), jid),
                )
                con.execute(
                    """INSERT INTO job_sources(job_id, source, source_id, last_seen_at, active)
                       VALUES (?,?,?,?,1)
                       ON CONFLICT(job_id, source) DO UPDATE SET source_id=excluded.source_id,
                         last_seen_at=excluded.last_seen_at, active=1""",
                    (jid, source, job.get("source_id", ""), now),
                )
                continue
            if existing is None:
                con.execute(
                    """INSERT INTO jobs (
                        id, source, source_id, company, title, url, canonical_url,
                        locations, primary_location, province, country, work_mode,
                        terms, lengths, languages, majors, field, category, salary, salary_source, posted_at,
                        advanced_degree, first_seen_at, last_seen_at, active, content_hash,
                        sponsorship, eligibility, raw
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        jid, source, job.get("source_id", ""), job["company"], job["title"], job["url"],
                        job.get("canonical_url", ""), _json(job.get("locations") or []),
                        job.get("primary_location", ""), job.get("province", ""), job.get("country", "CA"),
                        job.get("work_mode", ""), _json(job.get("terms") or []), _json(job.get("lengths") or []),
                        _json(job.get("languages") or []), _json(job.get("majors") or []),
                        job.get("field", "other"), job.get("category", "other"), job.get("salary", ""),
                        job.get("salary_source", ""),
                        job.get("posted_at", ""), 1 if job.get("advanced_degree") else 0,
                        now, now, 1, chash,
                        job.get("sponsorship", "not_needed" if job.get("country", "CA") == "CA" else "unverified"),
                        job.get("eligibility", "eligible"), _json(job.get("raw") or {}),
                    ),
                )
                new_ids.append(jid)
            else:
                changed = existing["content_hash"] != chash or existing["source"] != source
                url_changed = existing["url"] != job["url"]
                if not changed:
                    # Keep the earliest tracker's clean metadata, refresh recency/posting date.
                    con.execute(
                        "UPDATE jobs SET last_seen_at=?, active=1, posted_at=COALESCE(NULLIF(posted_at,''), ?) WHERE id=?",
                        (now, job.get("posted_at", ""), jid),
                    )
                else:
                    updated += 1
                    con.execute(
                        """UPDATE jobs SET source=?, source_id=?, company=?, title=?, url=?, canonical_url=?, locations=?,
                           primary_location=?, province=?, country=?, work_mode=?, terms=?, lengths=?,
                           languages=?, majors=?, field=?, category=?, salary=?, salary_source=?, posted_at=?, advanced_degree=?,
                           last_seen_at=?, active=1, content_hash=?,
                           description_text=CASE WHEN ? THEN NULL ELSE description_text END,
                           description_html=CASE WHEN ? THEN NULL ELSE description_html END,
                           description_status=CASE WHEN ? THEN 'pending' ELSE description_status END,
                           validation_status=CASE WHEN ? THEN 'unchecked' ELSE validation_status END,
                           validated_at=CASE WHEN ? THEN NULL ELSE validated_at END,
                           scored_at=NULL, match_score=NULL, llm_category=NULL, llm_reason=NULL,
                           llm_strengths=NULL, llm_gaps=NULL, raw=? WHERE id=?""",
                        (
                            source, job.get("source_id", ""),
                            job["company"], job["title"], job["url"], job.get("canonical_url", ""),
                            _json(job.get("locations") or []), job.get("primary_location", ""),
                            job.get("province", ""), job.get("country", "CA"), job.get("work_mode", ""),
                            _json(job.get("terms") or []), _json(job.get("lengths") or []),
                            _json(job.get("languages") or []), _json(job.get("majors") or []),
                            job.get("field", "other"), job.get("category", "other"), job.get("salary", ""),
                            job.get("salary_source", ""),
                            job.get("posted_at", ""), 1 if job.get("advanced_degree") else 0,
                            now, chash, url_changed, url_changed, url_changed, url_changed, url_changed, _json(job.get("raw") or {}), jid,
                        ),
                    )
                con.execute(
                    """UPDATE job_sources SET source_id=?, last_seen_at=?, active=1
                       WHERE job_id=? AND source=?""",
                    (job.get("source_id", ""), now, jid, source),
                )
            con.execute(
                """INSERT INTO job_sources(job_id, source, source_id, last_seen_at, active)
                   VALUES (?,?,?,?,1)
                   ON CONFLICT(job_id, source) DO UPDATE SET source_id=excluded.source_id,
                     last_seen_at=excluded.last_seen_at, active=1""",
                (jid, source, job.get("source_id", ""), now),
            )
    return new_ids, updated


def deactivate_missing_source(source: str, active_ids: set[str]) -> int:
    """Mark jobs no longer returned by a successfully-fetched source as inactive.

    A job stays active if another source still lists it.
    """
    now = utcnow()
    deactivated = 0
    with db() as con:
        rows = con.execute("SELECT job_id FROM job_sources WHERE source=? AND active=1", (source,)).fetchall()
        for row in rows:
            jid = row["job_id"]
            if jid not in active_ids:
                con.execute("UPDATE job_sources SET active=0, last_seen_at=? WHERE job_id=? AND source=?", (now, jid, source))
                other = con.execute(
                    "SELECT 1 FROM job_sources WHERE job_id=? AND active=1 LIMIT 1", (jid,)
                ).fetchone()
                if not other:
                    con.execute("UPDATE jobs SET active=0 WHERE id=?", (jid,))
                    deactivated += 1
    return deactivated


# ---------------------------------------------------------------------------
# Scoring / hydration persistence
# ---------------------------------------------------------------------------

def get_unscored_jobs(country: str = "CA") -> list[dict]:
    with db() as con:
        rows = con.execute(
            """SELECT * FROM jobs WHERE active=1 AND country=? AND scored_at IS NULL
               ORDER BY CASE WHEN posted_at >= date('now','-7 days') THEN 0 ELSE 1 END, posted_at DESC""",
            (country,),
        ).fetchall()
    return [_deserialize_job(dict(r)) for r in rows]


def get_active_jobs(country: str | None = "CA") -> list[dict]:
    with db() as con:
        if country is None:
            rows = con.execute("SELECT * FROM jobs WHERE active=1").fetchall()
        else:
            rows = con.execute("SELECT * FROM jobs WHERE active=1 AND country=?", (country,)).fetchall()
    return [_deserialize_job(dict(r)) for r in rows]


def _write_user_score(con: sqlite3.Connection, candidate_id: str, r: dict[str, Any], model: str, now: str) -> None:
    con.execute(
        """INSERT INTO user_scores
           (candidate_id, job_id, match_score, llm_category, llm_reason, llm_strengths, llm_gaps,
            llm_model, scored_at, summer_term)
           VALUES (?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(candidate_id, job_id) DO UPDATE SET
             match_score=excluded.match_score, llm_category=excluded.llm_category,
             llm_reason=excluded.llm_reason, llm_strengths=excluded.llm_strengths,
             llm_gaps=excluded.llm_gaps, llm_model=excluded.llm_model,
             scored_at=excluded.scored_at, summer_term=excluded.summer_term""",
        (
            candidate_id, r["id"], int(round(float(r["score"]))), r.get("category") or "Other",
            r.get("reason") or "", _json(r.get("strengths") or []), _json(r.get("gaps") or []),
            model, now, r.get("summer_term") or "Summer 2027",
        ),
    )


def save_scores(results: list[dict[str, Any]], model: str) -> int:
    """Save global/default-candidate scores (legacy jobs cache + default candidate's per-user scores)."""
    now = utcnow()
    n = 0
    with db() as con:
        for r in results:
            con.execute(
                """UPDATE jobs SET match_score=?, llm_category=?, llm_reason=?, llm_strengths=?,
                   llm_gaps=?, llm_model=?, scored_at=?, summer_term=? WHERE id=?""",
                (
                    int(round(float(r["score"]))), r.get("category") or "Other", r.get("reason") or "",
                    _json(r.get("strengths") or []), _json(r.get("gaps") or []), model, now,
                    r.get("summer_term") or "Summer 2027", r["id"],
                ),
            )
            # Mirror into the default candidate's per-user scores so her feed stays current.
            job_row = con.execute(
                "SELECT active, country, sponsorship, eligibility, validation_status FROM jobs WHERE id=?", (r["id"],)
            ).fetchone()
            if job_row and job_row["active"] and job_row["validation_status"] != "closed" and (
                job_row["country"] == "CA" or (job_row["sponsorship"] == "confirmed" and job_row["eligibility"] == "eligible")
            ):
                _write_user_score(con, DEFAULT_CANDIDATE_ID, r, model, now)
                con.execute(
                    """UPDATE candidates SET scoring_finished_at=?, updated_at=?,
                       scoring_total=(SELECT COUNT(*) FROM jobs WHERE active=1 AND (country='CA' OR (sponsorship='confirmed' AND eligibility='eligible')) AND COALESCE(validation_status,'unchecked') <> 'closed'),
                       scoring_scored=(SELECT COUNT(*) FROM user_scores us JOIN jobs j ON j.id=us.job_id
                         WHERE us.candidate_id=? AND j.active=1
                           AND (j.country='CA' OR (j.sponsorship='confirmed' AND j.eligibility='eligible'))
                           AND COALESCE(j.validation_status,'unchecked') <> 'closed')
                       WHERE id=?""",
                    (now, now, DEFAULT_CANDIDATE_ID, DEFAULT_CANDIDATE_ID),
                )
            n += 1
    return n


# ---------------------------------------------------------------------------
# Candidates + per-candidate scoring
# ---------------------------------------------------------------------------

def _public_candidate_row(row: Any) -> dict | None:
    if row is None:
        return None
    d = dict(row)
    prefs = _loads(d.get("preferences_json"), {})
    return {
        "id": d["id"],
        "name": d.get("name") or "Candidate",
        "initials": d.get("initials") or "?",
        "headline": d.get("headline") or "",
        "location": d.get("location") or "",
        "email": d.get("email") or "",
        "phone": d.get("phone") or "",
        "github": d.get("github") or "",
        "resume_filename": d.get("resume_filename") or "",
        "source": d.get("source") or "upload",
        "is_default": bool(d.get("is_default")),
        "scoring_status": d.get("scoring_status") or "pending",
        "scoring_message": d.get("scoring_message") or "",
        "scoring_total": int(d.get("scoring_total") or 0),
        "scoring_scored": int(d.get("scoring_scored") or 0),
        "target_term": prefs.get("target_term") or "Summer 2027",
        "target_term_short": "Summer '27",
        "created_at": d.get("created_at") or "",
        "updated_at": d.get("updated_at") or "",
    }


def get_candidate(candidate_id: str | None = None, include_profile: bool = False) -> dict | None:
    cid = candidate_id or DEFAULT_CANDIDATE_ID
    with db() as con:
        row = con.execute("SELECT * FROM candidates WHERE id=?", (cid,)).fetchone()
    if not row:
        return None
    d = _public_candidate_row(row)
    d["preferences"] = _loads(row["preferences_json"], {})
    if include_profile:
        prof = _loads(row["profile_json"], {})
        prof = prof if isinstance(prof, dict) else {}
        prof.setdefault("name", d["name"])
        prof.setdefault("initials", d["initials"])
        prof.setdefault("headline", d["headline"])
        prof.setdefault("location", d["location"])
        prof.setdefault("target_term", d["target_term"])
        prof["preferences"] = d["preferences"]
        d["profile"] = prof
        d["profile_version"] = row["profile_version"] or ""
        d["resume_path"] = row["resume_path"] or ""
        d["resume_mime"] = row["resume_mime"] or ""
        d["resume_size"] = int(row["resume_size"] or 0)
    return d


def list_candidates() -> list[dict]:
    with db() as con:
        rows = con.execute(
            "SELECT * FROM candidates ORDER BY is_default DESC, created_at ASC, name COLLATE NOCASE"
        ).fetchall()
    return [_public_candidate_row(r) for r in rows]


def get_default_candidate_id() -> str:
    return DEFAULT_CANDIDATE_ID


def find_candidate_by_resume_hash(sha256: str) -> dict | None:
    if not sha256:
        return None
    with db() as con:
        row = con.execute(
            """SELECT * FROM candidates WHERE resume_sha256=? AND source='upload'
               AND scoring_status IN ('ready','pending','scoring') ORDER BY created_at DESC LIMIT 1""",
            (sha256,),
        ).fetchone()
    return _public_candidate_row(row)


def create_candidate(data: dict[str, Any]) -> dict:
    now = utcnow()
    with db() as con:
        con.execute(
            """INSERT INTO candidates (
                id, name, initials, headline, location, email, phone, github,
                resume_filename, resume_path, resume_mime, resume_size, resume_sha256,
                profile_json, preferences_json, source, is_default, scoring_status, scoring_message,
                scoring_total, scoring_scored, profile_version, created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                data["id"], data["name"], data.get("initials", "?"), data.get("headline", ""),
                data.get("location", ""), data.get("email", ""), data.get("phone", ""), data.get("github", ""),
                data.get("resume_filename", ""), data.get("resume_path", ""), data.get("resume_mime", ""),
                int(data.get("resume_size") or 0), data.get("resume_sha256", ""),
                _json(data.get("profile") or {}), _json(data.get("preferences") or {}), "upload", 0,
                "pending", "Waiting to score…", int(data.get("scoring_total") or 0), 0,
                data.get("profile_version", ""), now, now,
            ),
        )
    return get_candidate(data["id"]) or {}


def delete_candidate(candidate_id: str) -> None:
    with db() as con:
        con.execute("DELETE FROM user_scores WHERE candidate_id=?", (candidate_id,))
        con.execute("DELETE FROM candidate_job_state WHERE candidate_id=?", (candidate_id,))
        con.execute("DELETE FROM candidates WHERE id=?", (candidate_id,))


def get_jobs_missing_candidate_scores(candidate_id: str) -> list[dict]:
    """Active, feed-eligible jobs that have no score row for this candidate yet."""
    with db() as con:
        rows = con.execute(
            f"""SELECT {_FEED_JOB_SELECT} FROM jobs j
               LEFT JOIN user_scores us ON us.job_id=j.id AND us.candidate_id=?
               WHERE j.active=1
                 AND (j.country='CA' OR (j.sponsorship='confirmed' AND j.eligibility='eligible')) AND COALESCE(j.validation_status,'unchecked') <> 'closed'
                 AND us.job_id IS NULL
               ORDER BY CASE WHEN j.posted_at >= date('now','-7 days') THEN 0 ELSE 1 END, j.posted_at DESC""",
            (candidate_id,),
        ).fetchall()
    return [_deserialize_job(dict(r)) for r in rows]


def count_scoreable_jobs() -> int:
    with db() as con:
        return int(con.execute(
            "SELECT COUNT(*) c FROM jobs WHERE active=1 AND (country='CA' OR (sponsorship='confirmed' AND eligibility='eligible')) AND COALESCE(validation_status,'unchecked') <> 'closed'"
        ).fetchone()["c"])


def count_candidate_scores(candidate_id: str) -> int:
    with db() as con:
        return int(con.execute(
            """SELECT COUNT(*) c FROM user_scores us JOIN jobs j ON j.id=us.job_id
               WHERE us.candidate_id=? AND j.active=1
                 AND (j.country='CA' OR (j.sponsorship='confirmed' AND j.eligibility='eligible'))
                 AND COALESCE(j.validation_status,'unchecked') <> 'closed'""",
            (candidate_id,),
        ).fetchone()["c"])


def save_user_scores(candidate_id: str, results: list[dict[str, Any]], model: str, profile_version: str = "") -> int:
    now = utcnow()
    n = 0
    with db() as con:
        for r in results:
            _write_user_score(con, candidate_id, r, model, now)
            n += 1
        total = int(con.execute(
            "SELECT COUNT(*) c FROM jobs WHERE active=1 AND (country='CA' OR (sponsorship='confirmed' AND eligibility='eligible')) AND COALESCE(validation_status,'unchecked') <> 'closed'"
        ).fetchone()["c"])
        scored = int(con.execute(
            """SELECT COUNT(*) c FROM user_scores us JOIN jobs j ON j.id=us.job_id
               WHERE us.candidate_id=? AND j.active=1
                 AND (j.country='CA' OR (j.sponsorship='confirmed' AND j.eligibility='eligible'))
                 AND COALESCE(j.validation_status,'unchecked') <> 'closed'""",
            (candidate_id,),
        ).fetchone()["c"])
        con.execute(
            """UPDATE candidates SET scoring_scored=?, scoring_total=?, updated_at=? WHERE id=?""",
            (scored, total, now, candidate_id),
        )
    return n


def update_candidate_scoring(candidate_id: str, **fields: Any) -> None:
    allowed = {"scoring_status", "scoring_message", "scoring_total", "scoring_scored", "scoring_started_at", "scoring_finished_at"}
    sets, params = [], []
    for k, v in fields.items():
        if k in allowed:
            sets.append(f"{k}=?")
            params.append(v)
    sets.append("updated_at=?")
    params.append(utcnow())
    params.append(candidate_id)
    with db() as con:
        con.execute(f"UPDATE candidates SET {', '.join(sets)} WHERE id=?", params)


def candidates_with_missing_scores() -> list[str]:
    with db() as con:
        rows = con.execute(
            """SELECT c.id FROM candidates c
               WHERE c.scoring_status IN ('pending','scoring','ready')
                 AND EXISTS (
                   SELECT 1 FROM jobs j
                   LEFT JOIN user_scores us ON us.job_id=j.id AND us.candidate_id=c.id
                   WHERE j.active=1
                     AND (j.country='CA' OR (j.sponsorship='confirmed' AND j.eligibility='eligible')) AND COALESCE(j.validation_status,'unchecked') <> 'closed'
                     AND us.job_id IS NULL
                 )
               ORDER BY c.is_default DESC, c.created_at ASC"""
        ).fetchall()
    return [r["id"] for r in rows]


def candidate_scoring_version(candidate_id: str) -> str:
    with db() as con:
        row = con.execute(
            "SELECT scoring_status, scoring_scored, scoring_finished_at, updated_at FROM candidates WHERE id=?",
            (candidate_id,),
        ).fetchone()
    if not row:
        return ""
    return f"{row['scoring_status']}:{row['scoring_scored']}:{row['scoring_finished_at'] or ''}"


def save_description(job_id: str, text: str, html_text: str, status: str, meta: dict | None = None,
                     updates: dict | None = None) -> None:
    """Store fetched posting content. `updates` may carry resolved location/work-mode/posted date."""
    now = utcnow()
    fields = ["description_text=?", "description_html=?", "description_status=?", "description_fetched_at=?", "description_meta=?"]
    params: list[Any] = [text, html_text, status, now, _json(meta or {})]
    allowed = {"posted_at", "work_mode", "primary_location", "province", "salary", "salary_source"}
    for key, val in (updates or {}).items():
        if key in allowed and val:
            fields.append(f"{key}=?")
            params.append(val)
    params.append(job_id)
    with db() as con:
        con.execute(f"UPDATE jobs SET {', '.join(fields)} WHERE id=?", params)


def get_job_row(job_id: str, candidate_id: str | None = None) -> dict | None:
    cid = candidate_id or DEFAULT_CANDIDATE_ID
    with db() as con:
        row = con.execute(
            f"""SELECT {_FEED_JOB_SELECT},
                      us.match_score AS match_score, us.llm_category AS llm_category,
                      us.llm_reason AS llm_reason, us.llm_strengths AS llm_strengths,
                      us.llm_gaps AS llm_gaps, us.llm_model AS llm_model,
                      us.scored_at AS scored_at, us.summer_term AS summer_term,
                      COALESCE(st.saved,0) AS saved, COALESCE(st.applied,0) AS applied
               FROM jobs j
               LEFT JOIN user_scores us ON us.job_id=j.id AND us.candidate_id=?
               LEFT JOIN candidate_job_state st ON st.job_id=j.id AND st.candidate_id=?
               WHERE j.id=?""",
            (cid, cid, job_id),
        ).fetchone()
        if not row:
            return None
        srcs = con.execute(
            "SELECT source, source_id, last_seen_at FROM job_sources WHERE job_id=? ORDER BY source", (job_id,)
        ).fetchall()
    d = _deserialize_job(dict(row))
    d["state"] = {"saved": bool(d.get("saved")), "applied": bool(d.get("applied"))}
    d["sources"] = [dict(s) for s in srcs]
    return d


def _deserialize_job(d: dict) -> dict:
    for key in ("locations", "terms", "lengths", "languages", "majors", "llm_strengths", "llm_gaps", "raw", "description_meta"):
        if key in d:
            d[key] = _loads(d[key], [] if key != "raw" and key != "description_meta" else {})
    return d


def jobs_needing_hydration(limit: int = 20, min_score: int = 46) -> list[dict]:
    """Top Canada roles whose full posting has not been fetched yet."""
    with db() as con:
        rows = con.execute(
            """SELECT * FROM jobs
               WHERE active=1 AND country='CA' AND scored_at IS NOT NULL AND match_score>=?
                 AND description_status='pending' AND COALESCE(validation_status,'unchecked') <> 'closed'
               ORDER BY match_score DESC, posted_at DESC LIMIT ?""",
            (min_score, limit),
        ).fetchall()
    return [_deserialize_job(dict(r)) for r in rows]


def jobs_needing_validation(limit: int = 35) -> list[dict]:
    """Feed-eligible roles to check against their live posting, prioritising new + high-match roles."""
    with db() as con:
        rows = con.execute(
            f"""SELECT * FROM (
                    SELECT {_FEED_JOB_SELECT},
                           COALESCE((SELECT MAX(us.match_score) FROM user_scores us WHERE us.job_id=j.id), j.match_score, 0) AS best_score
                    FROM jobs j
                    WHERE j.active=1
                      AND (j.country='CA' OR (j.sponsorship='confirmed' AND j.eligibility='eligible'))
                      AND COALESCE(j.validation_status,'unchecked') <> 'closed'
                ) t
                ORDER BY CASE WHEN validated_at IS NULL THEN 0 ELSE 1 END,
                         CASE WHEN validated_at IS NULL THEN -best_score ELSE 0 END,
                         COALESCE(validated_at,'') ASC,
                         best_score DESC,
                         posted_at DESC
                LIMIT ?""",
            (limit,),
        ).fetchall()
    return [_deserialize_job(dict(r)) for r in rows]


def set_job_validation(job_id: str, status: str, note: str = "") -> None:
    """Persist a live-posting check: status is 'open', 'closed' or 'unknown'."""
    if status not in {"open", "closed", "unknown"}:
        return
    with db() as con:
        con.execute(
            "UPDATE jobs SET validation_status=?, validated_at=?, validation_note=? WHERE id=?",
            (status, utcnow(), (note or "")[:240], job_id),
        )


def visa_checked_ids() -> set[str]:
    with db() as con:
        rows = con.execute("SELECT source_id FROM visa_checks WHERE source='aplyr'").fetchall()
    return {r["source_id"] for r in rows}


def visa_check_record(job: dict, status: str, result: dict | None, employer_url: str) -> None:
    with db() as con:
        con.execute(
            """INSERT INTO visa_checks(source, source_id, job_id, checked_at, status, employer_url, evidence, reason, raw)
               VALUES ('aplyr', ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(source, source_id) DO UPDATE SET checked_at=excluded.checked_at,
                 status=excluded.status, employer_url=excluded.employer_url, evidence=excluded.evidence,
                 reason=excluded.reason, raw=excluded.raw""",
            (
                job.get("source_id", ""), job.get("id"), utcnow(), status, employer_url,
                (result or {}).get("visa_evidence", ""), (result or {}).get("visa_reason", "") or (result or {}).get("reason", ""),
                _json(result or {}),
            ),
        )


def visa_confirmed_total() -> int:
    with db() as con:
        row = con.execute(
            "SELECT COUNT(*) c FROM jobs WHERE active=1 AND source='aplyr' AND sponsorship='confirmed'"
        ).fetchone()
    return int(row["c"] or 0)


def all_feed_rows(candidate_id: str | None = None, include_ineligible: bool = False) -> list[dict]:
    cid = candidate_id or DEFAULT_CANDIDATE_ID
    with db() as con:
        rows = con.execute(
            f"""SELECT {_FEED_JOB_SELECT},
                      us.match_score AS match_score, us.llm_category AS llm_category,
                      us.llm_reason AS llm_reason, us.llm_strengths AS llm_strengths,
                      us.llm_gaps AS llm_gaps, us.llm_model AS llm_model,
                      us.scored_at AS scored_at, us.summer_term AS summer_term,
                      COALESCE(st.saved,0) AS saved, COALESCE(st.applied,0) AS applied
               FROM jobs j
               JOIN user_scores us ON us.job_id=j.id AND us.candidate_id=?
               LEFT JOIN candidate_job_state st ON st.job_id=j.id AND st.candidate_id=?
               WHERE j.active=1 AND us.scored_at IS NOT NULL AND us.match_score IS NOT NULL
                 AND (j.country='CA' OR (j.sponsorship='confirmed' AND j.eligibility='eligible')) AND COALESCE(j.validation_status,'unchecked') <> 'closed'
                 AND (? OR j.eligibility='eligible')
                 AND (? OR j.country='CA')""",
            (cid, cid, 1 if include_ineligible else 0, 1),
        ).fetchall()
    rows_out = [_deserialize_job(dict(r)) for r in rows]
    from .textutil import dedupe_job_rows

    # Hide duplicate mirrors / cross-tracker repeats from the public feed.
    if not include_ineligible:
        return dedupe_job_rows(rows_out)
    return rows_out


def update_state(candidate_id: str, job_id: str, saved: bool | None = None, applied: bool | None = None) -> dict:
    cid = candidate_id or DEFAULT_CANDIDATE_ID
    now = utcnow()
    with db() as con:
        con.execute("INSERT OR IGNORE INTO candidate_job_state(candidate_id, job_id) VALUES (?, ?)", (cid, job_id))
        if saved is not None:
            con.execute(
                "UPDATE candidate_job_state SET saved=?, updated_at=? WHERE candidate_id=? AND job_id=?",
                (1 if saved else 0, now, cid, job_id),
            )
        if applied is not None:
            con.execute(
                "UPDATE candidate_job_state SET applied=?, updated_at=? WHERE candidate_id=? AND job_id=?",
                (1 if applied else 0, now, cid, job_id),
            )
        row = con.execute(
            "SELECT saved, applied FROM candidate_job_state WHERE candidate_id=? AND job_id=?", (cid, job_id)
        ).fetchone()
    return {"saved": bool(row["saved"]), "applied": bool(row["applied"])}


# ---------------------------------------------------------------------------
# Sync runs
# ---------------------------------------------------------------------------

def start_sync_run() -> int:
    with db() as con:
        cur = con.execute(
            "INSERT INTO sync_runs(started_at, status) VALUES (?, 'running')", (utcnow(),)
        )
        return int(cur.lastrowid)


def finish_sync_run(run_id: int, status: str, added: int = 0, updated: int = 0, scored: int = 0,
                    hydrated: int = 0, errors: list | None = None, details: dict | None = None) -> None:
    with db() as con:
        con.execute(
            """UPDATE sync_runs SET finished_at=?, status=?, added=?, updated=?, scored=?, hydrated=?,
               errors=?, details=? WHERE id=?""",
            (utcnow(), status, added, updated, scored, hydrated, _json(errors or []), _json(details or {}), run_id),
        )


def recover_stale_sync_runs() -> None:
    """On server startup, mark sync rows left 'running' by a killed process as interrupted."""
    with db() as con:
        con.execute(
            """UPDATE sync_runs SET status='failed', finished_at=COALESCE(finished_at, started_at),
               errors=? WHERE status='running'""",
            (_json([{"source": "pipeline", "error": "Interrupted before finishing (server restarted)"}]),),
        )


def recent_sync_runs(limit: int = 8) -> list[dict]:
    with db() as con:
        rows = con.execute("SELECT * FROM sync_runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["errors"] = _loads(d.get("errors"), [])
        d["details"] = _loads(d.get("details"), {})
        out.append(d)
    return out


def agg_counts(candidate_id: str | None = None) -> dict:
    cid = candidate_id or DEFAULT_CANDIDATE_ID
    with db() as con:
        total = con.execute("SELECT COUNT(*) c FROM jobs WHERE active=1").fetchone()["c"]
        ca = con.execute("SELECT COUNT(*) c FROM jobs WHERE active=1 AND country='CA'").fetchone()["c"]
        scored = con.execute("SELECT COUNT(*) c FROM user_scores WHERE candidate_id=?", (cid,)).fetchone()["c"]
        scored_active = con.execute(
            "SELECT COUNT(*) c FROM user_scores us JOIN jobs j ON j.id=us.job_id WHERE us.candidate_id=? AND j.active=1",
            (cid,),
        ).fetchone()["c"]
        saved = con.execute(
            "SELECT COUNT(*) c FROM candidate_job_state s JOIN jobs j ON j.id=s.job_id WHERE s.candidate_id=? AND s.saved=1 AND j.active=1",
            (cid,),
        ).fetchone()["c"]
        applied = con.execute(
            "SELECT COUNT(*) c FROM candidate_job_state s JOIN jobs j ON j.id=s.job_id WHERE s.candidate_id=? AND s.applied=1 AND j.active=1",
            (cid,),
        ).fetchone()["c"]
        sources = con.execute("SELECT COUNT(DISTINCT source) c FROM job_sources WHERE active=1").fetchone()["c"]
        candidates = con.execute("SELECT COUNT(*) c FROM candidates").fetchone()["c"]
    return {"total_active": total, "canada_active": ca, "scored": scored_active, "saved": saved, "applied": applied, "sources": sources, "candidates": candidates}
