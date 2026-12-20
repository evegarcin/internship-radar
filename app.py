"""Intern Radar — Flask API + static frontend.

Run:  python app.py   (or ./run.sh)

Supports the built-in generic demo profile plus any number of uploaded resumes.
Each candidate gets their own LLM scores, saved/applied state and resume file.
"""
from __future__ import annotations

import os
import time
from datetime import date, datetime, timezone

from flask import Flask, abort, jsonify, request, send_file, send_from_directory

from radar import candidates, db, pipeline
from radar.candidates import CandidateError
from radar.fetch_posting import hydrate_job
from radar.profile import PROFILE
from radar.sources import SOURCES
from radar.textutil import (
    adjust_match_score,
    age_days,
    category_meta,
    display_company,
    rank_score,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
PORT = int(os.environ.get("PORT", "8000"))

app = Flask(__name__, static_folder=STATIC_DIR, static_url_path="/static")
app.config["JSON_SORT_KEYS"] = False
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
app.config["MAX_CONTENT_LENGTH"] = candidates.MAX_RESUME_BYTES + 1024 * 1024  # small multipart overhead

CONFLICTING_TERMS = {"Winter 2027", "Fall 2027", "Spring 2027", "Summer 2028"}
STARTED_TS = time.time()


# ---------------------------------------------------------------------------
# Serializers
# ---------------------------------------------------------------------------

def _band(score: int | None) -> str:
    if score is None:
        return "unscored"
    if score >= 85:
        return "exceptional"
    if score >= 75:
        return "strong"
    if score >= 62:
        return "good"
    if score >= 48:
        return "stretch"
    return "weak"


def _feed_job(row: dict, today: date) -> dict:
    # Apply the term-length guardrail on read so the displayed score, band,
    # saves, summary counts and ranking all agree without mutating stored LLM output.
    score = adjust_match_score(row.get("match_score"), row.get("lengths") or [])
    posted = row.get("posted_at") or ""
    return {
        "id": row["id"],
        "company": display_company(row["company"]),
        "title": row["title"],
        "url": row["url"],
        "location": row.get("primary_location") or "Canada",
        "locations": row.get("locations") or [],
        "province": row.get("province") or "",
        "country": row.get("country") or "CA",
        "work_mode": row.get("work_mode") or "",
        "terms": row.get("terms") or [],
        "lengths": row.get("lengths") or [],
        "salary": row.get("salary") or "",
        "salary_source": row.get("salary_source") or ("posting" if (row.get("description_status") == "ok" and not row.get("salary_source")) else ""),
        "validation_status": row.get("validation_status") or "unchecked",
        "validated_at": row.get("validated_at") or "",
        "validation_note": row.get("validation_note") or "",
        "posted_at": posted,
        "age_days": age_days(posted, today),
        "first_seen_at": row.get("first_seen_at") or "",
        "match_score": int(score) if score is not None else None,
        "rank_score": rank_score(score, posted, today),
        "band": _band(score),
        "category": row.get("llm_category") or "Other",
        "field_category": row.get("category") or "other",
        "reason": row.get("llm_reason") or "",
        "strengths": row.get("llm_strengths") or [],
        "gaps": row.get("llm_gaps") or [],
        "summer_term": row.get("summer_term") or "Summer 2027",
        "sponsorship": row.get("sponsorship") or "not_needed",
        "visa_evidence": row.get("visa_evidence") or "",
        "source": row.get("source") or "",
        "source_label": (SOURCES.get(row.get("source") or "") or {}).get("label", row.get("source") or ""),
        "duplicate_count": row.get("duplicate_count", 0),
        "description_status": row.get("description_status") or "pending",
        "has_posting": row.get("description_status") == "ok",
        "saved": bool(row.get("saved")),
        "applied": bool(row.get("applied")),
        "llm_model": row.get("llm_model") or "",
    }


def _detail_job(row: dict, today: date) -> dict:
    d = _feed_job(row, today)
    d.update(
        {
            "description_text": row.get("description_text") or "",
            "description_meta": row.get("description_meta") or {},
            "description_fetched_at": row.get("description_fetched_at") or "",
            "validation_note": row.get("validation_note") or "",
            "eligibility": row.get("eligibility") or "eligible",
            "sources": row.get("sources") or [],
            "state": row.get("state") or {"saved": d["saved"], "applied": d["applied"]},
            "raw_posted_at": row.get("posted_at") or "",
            "category_color": (category_meta().get(d["category"]) or {}).get("color", "gray"),
        }
    )
    d["saved"] = bool(d["state"].get("saved"))
    d["applied"] = bool(d["state"].get("applied"))
    if d.get("match_score") is None:
        d["reason"] = d.get("reason") or "This role hasn't been scored for this candidate yet."
    return d


def _feed_rows(candidate_id: str) -> list[dict]:
    today = date.today()
    rows = db.all_feed_rows(candidate_id)
    out = []
    for r in rows:
        if (adjust_match_score(r.get("match_score"), r.get("lengths") or []) or 0) < pipeline.MIN_FEED_SCORE:
            continue
        if (r.get("summer_term") or "") in CONFLICTING_TERMS:
            continue
        if r.get("country") != "CA" and not (r.get("sponsorship") == "confirmed" and r.get("eligibility") == "eligible"):
            continue
        out.append(r)
    return out


def _summary(jobs: list[dict], today: date) -> dict:
    def within(days: int, j: dict) -> bool:
        a = j.get("age_days")
        return a is not None and a <= days

    return {
        "matches": len(jobs),
        "exceptional": sum(1 for j in jobs if j["match_score"] >= 85),
        "strong": sum(1 for j in jobs if j["match_score"] >= 75),
        "good": sum(1 for j in jobs if j["match_score"] >= 62),
        "new_week": sum(1 for j in jobs if within(7, j)),
        "new_today": sum(1 for j in jobs if within(1, j)),
        "canada": sum(1 for j in jobs if j["country"] == "CA"),
        "visa_sponsored": sum(1 for j in jobs if j["country"] != "CA" and j["sponsorship"] == "confirmed"),
        "saved": sum(1 for j in jobs if j["saved"]),
        "applied": sum(1 for j in jobs if j["applied"]),
        "top_score": max((j["match_score"] for j in jobs), default=0),
        "median_score": sorted(j["match_score"] for j in jobs)[len(jobs) // 2] if jobs else 0,
    }


def _sync_payload(candidate: dict | None = None) -> dict:
    status = pipeline.get_status()
    last = db.get_meta("last_sync", None) or {}
    sources = db.get_meta("sources", {}) or {}
    usage = db.get_meta("llm_usage_total", {}) or {}
    base_version = f"{last.get('finished_at') or 'never'}|{status.get('state')}|{status.get('finished_at') or ''}"
    version = base_version
    if candidate:
        version += f"|{candidate['id']}:{db.candidate_scoring_version(candidate['id'])}"
    return {
        "status": status,
        "last_sync": last,
        "sources": sources,
        "usage": usage,
        "version": version,
        "interval_minutes": pipeline.SYNC_INTERVAL_MINUTES,
        "model": __import__("radar.llm", fromlist=["model_name"]).model_name(),
        "llm_configured": __import__("radar.llm", fromlist=["is_configured"]).is_configured(),
        "candidate": candidate,
        "server_time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def _resolve_candidate(candidate_id: str | None) -> dict | None:
    return db.get_candidate(candidate_id) if candidate_id else db.get_candidate(db.DEFAULT_CANDIDATE_ID)


def _candidate_or_404(candidate_id: str | None) -> dict:
    cand = _resolve_candidate(candidate_id)
    if not cand:
        abort(404, description="Candidate not found")
    return cand


def _ensure_scoring_if_needed(cand: dict) -> dict:
    """Kick off/resume background scoring if this candidate is pending or still working."""
    if cand.get("scoring_status") in {"pending", "scoring"}:
        try:
            candidates.enqueue_scoring(cand["id"])
        except Exception:
            pass
    return cand


def _candidate_stub(cand: dict) -> dict:
    return {
        "id": cand["id"], "name": cand["name"], "initials": cand["initials"],
        "headline": cand["headline"], "location": cand["location"],
        "target_term": cand.get("target_term") or "Summer 2027",
        "target_term_short": "Summer '27",
        "is_default": bool(cand.get("is_default")),
    }


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    return send_from_directory(STATIC_DIR, "index.html")


@app.route("/favicon.ico")
def favicon():
    return send_from_directory(STATIC_DIR, "favicon.svg", mimetype="image/svg+xml")


@app.route("/api/feed")
def api_feed():
    today = date.today()
    cand = _candidate_or_404(request.args.get("candidate_id"))
    _ensure_scoring_if_needed(cand)
    rows = _feed_rows(cand["id"])
    jobs = [_feed_job(r, today) for r in rows]
    jobs.sort(key=lambda j: (-j["rank_score"], -j["match_score"], j["company"]))
    for rank, j in enumerate(jobs, 1):
        j["rank"] = rank
    fresh_cand = db.get_candidate(cand["id"]) or cand
    return jsonify(
        {
            "jobs": jobs,
            "summary": _summary(jobs, today),
            "candidate": fresh_cand,
            "candidates": db.list_candidates(),
            "profile": _candidate_stub(fresh_cand),
            "sync": _sync_payload(fresh_cand),
            "today": today.isoformat(),
        }
    )


@app.route("/api/status")
def api_status():
    today = date.today()
    cand = _candidate_or_404(request.args.get("candidate_id"))
    _ensure_scoring_if_needed(cand)
    rows = _feed_rows(cand["id"])
    jobs = [_feed_job(r, today) for r in rows]
    fresh_cand = db.get_candidate(cand["id"]) or cand
    payload = _sync_payload(fresh_cand)
    payload["summary"] = _summary(jobs, today)
    payload["counts"] = db.agg_counts(cand["id"])
    payload["candidate"] = fresh_cand
    payload["server_time"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return jsonify(payload)


@app.route("/api/jobs/<job_id>")
def api_job(job_id: str):
    cand = _candidate_or_404(request.args.get("candidate_id"))
    row = db.get_job_row(job_id, cand["id"])
    if not row:
        abort(404, description="Job not found")
    # Fetch the live posting on first open (or retry a stale failure).
    if row.get("country") == "CA" and not (row.get("description_status") == "ok" and row.get("description_text")):
        try:
            hydrate_job(row)
        except Exception:
            pass
        row = db.get_job_row(job_id, cand["id"]) or row
    return jsonify({"job": _detail_job(row, date.today())})


@app.route("/api/jobs/<job_id>/state", methods=["PATCH", "POST"])
def api_job_state(job_id: str):
    body = request.get_json(silent=True) or {}
    cand = _candidate_or_404(body.get("candidate_id") or request.args.get("candidate_id"))
    if not db.get_job_row(job_id, cand["id"]):
        abort(404, description="Job not found")
    saved = bool(body["saved"]) if "saved" in body else None
    applied = bool(body["applied"]) if "applied" in body else None
    state = db.update_state(cand["id"], job_id, saved=saved, applied=applied)
    return jsonify({"id": job_id, "candidate_id": cand["id"], "state": state})


@app.route("/api/profile")
def api_profile():
    cand = db.get_candidate(request.args.get("candidate_id"), include_profile=True)
    if not cand:
        abort(404, description="Candidate not found")
    public = {k: v for k, v in cand.items() if k not in {"profile", "preferences", "profile_version", "resume_path", "resume_mime", "resume_size"}}
    return jsonify({
        "profile": cand["profile"],
        "preferences": cand.get("preferences") or {},
        "candidate": public,
        "candidates": db.list_candidates(),
    })


@app.route("/api/resume.pdf")
def api_resume():
    cand = db.get_candidate(db.DEFAULT_CANDIDATE_ID) or {}
    return _serve_resume(db.DEFAULT_CANDIDATE_ID, download_name=cand.get("resume_filename") or "resume.pdf")


def _serve_resume(candidate_id: str, download_name: str | None = None):
    cand = db.get_candidate(candidate_id, include_profile=True)
    if not cand:
        abort(404, description="Candidate not found")
    rel = (cand.get("resume_path") or "").replace("\\", "/")
    if not rel:
        abort(404, description="No resume stored for this candidate")
    # Only files Radar stored itself can be served: a single local file at the data root
    # for the built-in profile (never committed to git) or files under data/uploads.
    if cand.get("is_default") and rel == os.path.basename(rel):
        abs_path = os.path.realpath(os.path.join(db.DATA_DIR, rel))
        if not abs_path.startswith(os.path.realpath(db.DATA_DIR) + os.sep):
            abort(404)
    elif rel.startswith("uploads/"):
        abs_path = os.path.realpath(os.path.join(db.DATA_DIR, rel))
        upload_root = os.path.realpath(db.UPLOAD_DIR)
        if not abs_path.startswith(upload_root + os.sep):
            abort(404)
    else:
        abort(404)
    if not os.path.isfile(abs_path):
        abort(404, description="Resume file is missing from local storage")
    return send_file(
        abs_path, mimetype=cand.get("resume_mime") or "application/octet-stream",
        download_name=download_name or cand.get("resume_filename") or "resume.pdf",
    )


@app.route("/api/candidates")
def api_candidates():
    return jsonify({"candidates": db.list_candidates(), "default_id": db.DEFAULT_CANDIDATE_ID})


@app.route("/api/candidates/<candidate_id>/resume")
def api_candidate_resume(candidate_id: str):
    return _serve_resume(candidate_id)


@app.route("/api/candidates/upload", methods=["POST"])
def api_upload_candidate():
    try:
        if "resume" not in request.files:
            raise CandidateError(400, "Choose a resume file to upload.")
        f = request.files["resume"]
        cand, existing = candidates.create_from_upload(f, request.form.to_dict())
    except CandidateError as e:
        return jsonify({"error": "upload_failed", "message": e.message}), e.status_code
    except Exception as e:
        return jsonify({"error": "upload_failed", "message": f"We couldn't process that resume ({type(e).__name__}). Try again or upload PDF/TXT."}), 500
    fresh = db.get_candidate(cand["id"]) or cand
    return jsonify({"candidate": fresh, "existing": existing, "candidates": db.list_candidates()}), (200 if existing else 201)


@app.route("/api/candidates/<candidate_id>/retry", methods=["POST"])
def api_retry_candidate(candidate_id: str):
    try:
        cand = candidates.retry_candidate_scoring(candidate_id)
    except CandidateError as e:
        return jsonify({"error": "retry_failed", "message": e.message}), e.status_code
    return jsonify({"candidate": cand, "accepted": True}), 202


@app.route("/api/candidates/<candidate_id>", methods=["DELETE"])
def api_delete_candidate(candidate_id: str):
    try:
        candidates.delete_candidate(candidate_id)
    except CandidateError as e:
        return jsonify({"error": "delete_failed", "message": e.message}), e.status_code
    return jsonify({"deleted": True, "candidates": db.list_candidates(), "fallback_id": db.DEFAULT_CANDIDATE_ID})


@app.route("/api/sync", methods=["POST"])
def api_sync():
    accepted, message = pipeline.trigger_sync("manual")
    return jsonify({"accepted": accepted, "message": message, "status": pipeline.get_status()}), (202 if accepted else 409)


@app.route("/api/activity")
def api_activity():
    return jsonify({"runs": db.recent_sync_runs(10), "sources": db.get_meta("sources", {}) or {}})


@app.route("/api/health")
def api_health():
    return jsonify({"ok": True, "uptime_seconds": round(time.time() - STARTED_TS), "db": os.path.basename(db.DB_PATH), "candidates": len(db.list_candidates())})


@app.errorhandler(413)
def too_large(e):
    if request.path.startswith("/api/"):
        return jsonify({"error": "too_large", "message": "That file is over the 8 MB resume limit."}), 413
    return "File too large", 413


@app.errorhandler(404)
def not_found(e):
    if request.path.startswith("/api/"):
        return jsonify({"error": "not_found", "message": str(getattr(e, "description", "Not found"))}), 404
    return send_from_directory(STATIC_DIR, "index.html")


@app.errorhandler(500)
def server_error(e):
    return jsonify({"error": "server_error", "message": "Something went wrong on the server."}), 500


if __name__ == "__main__":
    db.init_db()
    db.recover_stale_sync_runs()
    candidates.resume_pending()
    pipeline.start_scheduler()
    print(f"\n  Intern Radar → http://127.0.0.1:{PORT}\n")
    app.run(host="127.0.0.1", port=PORT, debug=False, threaded=True, use_reloader=False)
