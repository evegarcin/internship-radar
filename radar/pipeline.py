"""Sync orchestrator: fetch trackers -> dedupe/upsert -> LLM match -> hydrate postings.

Run a one-off sync:  python -m radar.pipeline
The Flask app starts a background scheduler that calls trigger_sync("schedule")
every RADAR_SYNC_MINUTES (default 10).
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import datetime, timezone
from typing import Any

from . import candidates as candidate_mgr, db, llm
from .fetch_posting import hydrate_jobs, validate_jobs
from .profile import PROFILE_VERSION
from .sources import (
    SOURCES,
    fetch_source,
    is_relevant_canada_job,
)
from .textutil import canonical_url, make_job_id

CA_SOURCES = ("coawp", "dreamwork", "simplify", "linkedin")
ALL_SOURCES = ("coawp", "dreamwork", "simplify", "linkedin", "aplyr")
SYNC_INTERVAL_MINUTES = int(os.environ.get("RADAR_SYNC_MINUTES", "10"))
MIN_FEED_SCORE = 46

_LOCK = threading.Lock()
_STATUS_LOCK = threading.Lock()
_STATUS: dict[str, Any] = {
    "state": "idle",
    "phase": "idle",
    "message": "Waiting for first sync",
    "started_at": None,
    "finished_at": None,
    "added": 0,
    "updated": 0,
    "scored": 0,
    "total_to_score": 0,
    "hydrated": 0,
    "validated": 0,
    "closed": 0,
    "errors": [],
    "usage": {},
    "reason": "",
}
_RUNNING = {"active": False}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _set_status(**kwargs) -> None:
    with _STATUS_LOCK:
        _STATUS.update(kwargs)


def get_status() -> dict:
    with _STATUS_LOCK:
        return dict(_STATUS)


def is_running() -> bool:
    return bool(_RUNNING["active"])


# ---------------------------------------------------------------------------
# Fallback scoring if the LLM is unavailable for a particular job/batch
# ---------------------------------------------------------------------------

def heuristic_score(job: dict) -> dict:
    """Deterministic backup score used only when the LLM call fails after retries."""
    t = (job.get("title") or "").lower()
    cat = job.get("category") or ""
    score = 45
    llm_cat = "Other"
    if re.search(r"data scien|machine learning|\bml\b|\bai\b|artificial intelligence|deep learning|nlp|llm|computer vision", t):
        score, llm_cat = 76, "AI & Machine Learning"
    elif re.search(r"data engineer|analytics engineer|bi\b|business intelligence", t):
        score, llm_cat = 74, "Data & Analytics"
    elif re.search(r"data|analytic|statistic|insight|reporting|business intelligence|\bbi\b", t):
        score, llm_cat = 78, "Data & Analytics"
    elif re.search(r"actuar|insurance|underwriting|claims", t):
        score, llm_cat = 72, "Actuarial & Insurance"
    elif re.search(r"\bquant|trading|capital markets|investment|portfolio|equity|fixed income|asset management|valuation", t):
        score, llm_cat = 70, "Quant & Finance"
    elif re.search(r"risk|credit|treasury|financ|banking|audit|accounting|tax\b", t):
        score, llm_cat = 58, "Quant & Finance"
    elif re.search(r"strateg|consult|business analyst|business analysis|market research|pricing|economic|corporate development|transformation", t):
        score, llm_cat = 68, "Business & Strategy"
    elif re.search(r"product|project|program|operations|supply chain|procurement|planning", t):
        score, llm_cat = 55, "Business & Strategy"
    elif re.search(r"software|developer|engineer|devops|cloud|full.?stack|backend|frontend|mobile|qa\b|quality assurance", t):
        score, llm_cat = 45, "Product & Tech"
    elif re.search(r"nurse|clinical|labour|maintenance|warehouse|cook|clerk|tour|forestry|wastewater|recreation", t):
        score, llm_cat = 18, "Other"
    lengths = job.get("lengths") or []
    if isinstance(lengths, str):
        try:
            lengths = json.loads(lengths)
        except Exception:
            lengths = []
    if any(int(n) >= 12 for n in lengths if str(n).isdigit()) and not any(int(n) <= 4 for n in lengths if str(n).isdigit()):
        score -= 8
    if re.search(r"mba|phd|master", t):
        score -= 20
    score = max(5, min(92, score))
    return {
        "id": job["id"],
        "score": score,
        "category": llm_cat,
        "reason": "Scored by the backup keyword model while the LLM was unavailable — refresh to re-score.",
        "strengths": ["Quantitative coursework and projects", "R, Python, SQL and Excel skills"],
        "gaps": ["Verify fit in the full posting"],
        "summer_term": "Summer 2027",
        "fallback": True,
    }


# ---------------------------------------------------------------------------
# Main sync
# ---------------------------------------------------------------------------

def _dedupe_jobs(jobs: list[dict]) -> list[dict]:
    seen: set[str] = set()
    out: list[dict] = []
    for j in jobs:
        if j["id"] in seen:
            continue
        seen.add(j["id"])
        out.append(j)
    return out


def _choose_hydrate_limit(reason: str) -> int:
    try:
        n = int(os.environ.get("RADAR_HYDRATE_LIMIT", ""))
        if n >= 0:
            return n
    except Exception:
        pass
    if reason == "initial":
        return 90
    return 20


def run_sync(reason: str = "manual", hydrate: bool = True, visa: bool = True,
             hydrate_limit: int | None = None) -> dict:
    """Run the full pipeline synchronously. Safe to call from CLI or a worker thread."""
    if not _LOCK.acquire(blocking=False):
        return {"ok": False, "skipped": True, "message": "A sync is already running"}
    _RUNNING["active"] = True
    started = now_iso()
    run_id = db.start_sync_run()
    _set_status(
        state="running", phase="fetching", message="Checking live internship trackers…",
        started_at=started, finished_at=None, added=0, updated=0, scored=0, total_to_score=0,
        hydrated=0, validated=0, closed=0, errors=[], usage={}, reason=reason, run_id=run_id,
    )
    errors: list[dict] = []
    usage: dict[str, Any] = {}
    added_total = 0
    updated_total = 0
    scored_total = 0
    hydrated_total = 0
    validated_total = 0
    closed_total = 0
    deactivated_total = 0
    try:
        db.init_db()

        # ---- 1. Fetch every tracker concurrently --------------------------------
        fetches: dict[str, Any] = {}
        fetch_threads = []
        results_box: dict[str, Any] = {}

        def _fetch(name: str):
            results_box[name] = fetch_source(name)

        for name in ALL_SOURCES:
            th = threading.Thread(target=_fetch, args=(name,), daemon=True)
            th.start()
            fetch_threads.append((name, th))
        for name, th in fetch_threads:
            th.join(timeout=70)
        for name in ALL_SOURCES:
            if name in results_box:
                fetches[name] = results_box[name]
            else:
                errors.append({"source": name, "error": "Timed out fetching source"})

        source_meta = db.get_meta("sources", {}) or {}
        ca_sources_ok = 0
        for name in ALL_SOURCES:
            f = fetches.get(name)
            if not f:
                source_meta[name] = {**source_meta.get(name, {}), "ok": False, "error": "timeout", "fetched_at": now_iso()}
                continue
            if not f.ok:
                errors.append({"source": name, "error": f.error})
                source_meta[name] = {
                    "label": SOURCES[name]["label"], "repo": SOURCES[name]["repo"],
                    "ok": False, "error": f.error, "fetched_at": f.fetched_at,
                }
                continue

            if name in CA_SOURCES:
                ca_sources_ok += 1
                relevant_jobs = _dedupe_jobs([j for j in f.jobs if is_relevant_canada_job(j)])
                new_ids, updated = db.upsert_jobs(relevant_jobs, name)
                added_total += len(new_ids)
                updated_total += updated
                deactivated_total += db.deactivate_missing_source(name, {j["id"] for j in relevant_jobs})
                source_meta[name] = {
                    "label": SOURCES[name]["label"], "repo": SOURCES[name]["repo"], "ok": True,
                    "fetched_at": f.fetched_at, "generated_at": f.generated_at,
                    "raw_count": f.raw_count, "relevant_count": len(relevant_jobs),
                    "new_count": len(new_ids), "error": "",
                }
            else:
                source_meta[name] = {
                    "label": SOURCES[name]["label"], "repo": SOURCES[name]["repo"], "ok": True,
                    "fetched_at": f.fetched_at, "generated_at": f.generated_at,
                    "raw_count": f.raw_count, "relevant_count": len(f.jobs),
                    "new_count": 0, "error": "",
                }
        db.set_meta("sources", source_meta)

        # ---- 2. LLM scoring of unscored Canada roles -----------------------------
        unscored = db.get_unscored_jobs("CA")
        _set_status(phase="scoring", total_to_score=len(unscored), added=added_total, updated=updated_total)
        if unscored:
            if llm.is_configured():
                def progress(done: int, total: int):
                    _set_status(phase="scoring", scored=min(done, total), total_to_score=total,
                                message=f"Scoring roles with {llm.model_name().split('/')[-1]}… {done}/{total}")

                _set_status(message=f"Scoring {len(unscored)} roles with {llm.model_name().split('/')[-1]}…")
                results, usage = llm.score_jobs(unscored, batch_size=12, workers=4, progress=progress)
                if results:
                    scored_total = db.save_scores(results, llm.model_name())
                # Anything still unscored after retries: one last small-pass attempt, then backup score.
                still = db.get_unscored_jobs("CA")
                if still:
                    results2, usage2 = llm.score_jobs(still, batch_size=4, workers=2)
                    if results2:
                        scored_total += db.save_scores(results2, llm.model_name())
                    for k in ("prompt_tokens", "completion_tokens", "cost", "calls"):
                        usage[k] = usage.get(k, 0) + usage2.get(k, 0)
                    still = db.get_unscored_jobs("CA")
                    if still:
                        fb = [heuristic_score(j) for j in still]
                        scored_total += db.save_scores(fb, "heuristic-fallback")
                        errors.append({"source": "llm", "error": f"LLM did not return scores for {len(still)} roles; backup scores used"})
            else:
                fb = [heuristic_score(j) for j in unscored]
                scored_total = db.save_scores(fb, "heuristic-fallback")
                errors.append({"source": "llm", "error": "No LLM API key configured; backup keyword scores used"})
        else:
            _set_status(scored=0, total_to_score=0)
        usage_total = db.get_meta("llm_usage_total", {}) or {}
        for k in ("prompt_tokens", "completion_tokens", "cost", "calls"):
            usage_total[k] = float(usage_total.get(k, 0) or 0) + float(usage.get(k, 0) or 0)
        db.set_meta("llm_usage_total", usage_total)
        _set_status(usage=usage)

        # ---- 3. Strict visa lane for out-of-Canada roles (optional) ---------------
        if visa and os.environ.get("RADAR_VISA_LANE", "1") not in {"0", "false", "False"}:
            try:
                _set_status(phase="visa", message="Checking out-of-Canada roles for explicit visa sponsorship…")
                visa_summary = sync_visa_lane(fetches.get("aplyr"), errors=errors)
                source_meta = db.get_meta("sources", {}) or {}
                if "aplyr" in source_meta and fetches.get("aplyr") and fetches["aplyr"].ok:
                    source_meta["aplyr"].update({
                        "checked_new": visa_summary.get("checked", 0),
                        "confirmed_total": visa_summary.get("confirmed_total", 0),
                        "message": visa_summary.get("message", ""),
                    })
                    db.set_meta("sources", source_meta)
                usage_v = visa_summary.get("usage") or {}
                if usage_v:
                    for k in ("prompt_tokens", "completion_tokens", "cost", "calls"):
                        usage_total[k] = float(usage_total.get(k, 0) or 0) + float(usage_v.get(k, 0) or 0)
                    db.set_meta("llm_usage_total", usage_total)
            except Exception as e:  # never fail the Canada feed because of the visa lane
                errors.append({"source": "aplyr", "error": f"Visa lane: {type(e).__name__}: {e}"})

        # ---- 3.5 Catch up other uploaded candidates on any new/changed roles ----------
        # Runs in background scoring threads so it overlaps with posting hydration below.
        try:
            candidate_mgr.enqueue_missing_for_all()
        except Exception as e:
            errors.append({"source": "candidates", "error": f"Candidate scoring queue: {type(e).__name__}: {e}"})

        # ---- 4. Hydrate full postings for top roles so clicks open instantly ------
        if hydrate:
            limit = _choose_hydrate_limit(reason) if hydrate_limit is None else hydrate_limit
            if limit > 0:
                _set_status(phase="hydrating", message="Fetching full postings for top matches…")
                todo = db.jobs_needing_hydration(limit=limit, min_score=MIN_FEED_SCORE)
                if todo:
                    hydrated_total = hydrate_jobs(todo, max_workers=8)
                _set_status(hydrated=hydrated_total)

        # ---- 4.5 Validate that live postings are still open ------------------------
        # ATS 404/410 or explicit "no longer accepting applications" => closed and
        # hidden from every feed. Transient errors/rate limits stay 'unknown'.
        default_val_limit = 80 if reason == "initial" else 35
        try:
            validate_limit = int(os.environ.get("RADAR_VALIDATE_LIMIT", str(default_val_limit)))
        except Exception:
            validate_limit = default_val_limit
        if validate_limit > 0:
            _set_status(phase="validating", message="Verifying postings are still open…")
            todo_val = db.jobs_needing_validation(limit=validate_limit)
            if todo_val:
                val_summary = validate_jobs(todo_val, max_workers=10)
                validated_total = int(val_summary.get("checked") or 0)
                closed_total = int(val_summary.get("closed") or 0)
            _set_status(validated=validated_total, closed=closed_total)

        # ---- 5. Wrap up ----------------------------------------------------------
        status = "success" if not errors else ("partial" if ca_sources_ok > 0 else "failed")
        finished = now_iso()
        details = {
            "sources_ok": [n for n in ALL_SOURCES if (fetches.get(n) and fetches[n].ok)],
            "ca_sources_ok": ca_sources_ok,
            "deactivated": deactivated_total,
            "validated": validated_total,
            "closed": closed_total,
            "usage": usage,
            "profile_version": PROFILE_VERSION,
            "scoring_prompt_version": llm.SCORING_PROMPT_VERSION,
            "model": llm.model_name(),
            "min_feed_score": MIN_FEED_SCORE,
        }
        db.finish_sync_run(run_id, status, added=added_total, updated=updated_total, scored=scored_total,
                           hydrated=hydrated_total, errors=errors, details=details)
        db.set_meta("last_sync", {
            "finished_at": finished, "status": status, "added": added_total, "updated": updated_total,
            "scored": scored_total, "hydrated": hydrated_total, "validated": validated_total,
            "closed": closed_total, "errors": errors, "details": details,
        })
        _set_status(
            state="idle", phase="done",
            message=("Up to date" if status == "success" else "Up to date (some sources had issues)"),
            finished_at=finished, added=added_total, updated=updated_total, scored=scored_total,
            hydrated=hydrated_total, validated=validated_total, closed=closed_total, errors=errors,
        )
        return {"ok": ca_sources_ok > 0, "status": status, "added": added_total, "updated": updated_total,
                "scored": scored_total, "hydrated": hydrated_total, "validated": validated_total,
                "closed": closed_total, "errors": errors, "usage": usage}
    except Exception as e:
        errors.append({"source": "pipeline", "error": f"{type(e).__name__}: {e}"})
        try:
            db.finish_sync_run(run_id, "failed", added=added_total, updated=updated_total, scored=scored_total,
                               hydrated=hydrated_total, errors=errors, details={})
        except Exception:
            pass
        _set_status(state="error", phase="failed", message=f"Sync failed: {type(e).__name__}: {e}",
                    finished_at=now_iso(), errors=errors)
        return {"ok": False, "status": "failed", "error": str(e), "errors": errors}
    finally:
        _RUNNING["active"] = False
        _LOCK.release()


def _worker(reason: str) -> None:
    try:
        run_sync(reason=reason)
    except Exception as e:
        _set_status(state="error", phase="failed", message=f"Sync failed: {e}")


def trigger_sync(reason: str = "manual") -> tuple[bool, str]:
    """Start sync in a background thread. Returns (accepted, message)."""
    if _RUNNING["active"] or _LOCK.locked():
        return False, "A sync is already running"
    th = threading.Thread(target=_worker, args=(reason,), name="radar-sync", daemon=True)
    th.start()
    return True, "Sync started"


# ---------------------------------------------------------------------------
# Strict visa lane
# ---------------------------------------------------------------------------

def _resolve_aplyr_employer_url(aplyr_url: str) -> str:
    """Aplyr pages usually link out to the employer's ATS. Return that URL if found."""
    import requests
    from bs4 import BeautifulSoup
    from urllib.parse import urlparse

    bad_hosts = ("aplyr.ai", "logo.dev", "twitter.com", "x.com", "linkedin.com", "facebook.com",
                 "statuspage.io", "google.com", "apple.com", "youtube.com", "instagram.com")
    good_hints = ("myworkdayjobs", "greenhouse.io", "lever.co", "ashbyhq", "smartrecruiters",
                  "icims", "workable", "bamboohr", "recruitee", "eightfold", "jobvite",
                  "oraclecloud", "successfactors", "sapsf", "dayforce", "ultipro", "adp.com")
    try:
        r = requests.get(
            aplyr_url.split("?")[0],
            headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/131 Safari/537.36"},
            timeout=14,
        )
        if r.status_code != 200:
            return ""
        soup = BeautifulSoup(r.text, "html.parser")
        best, best_score = "", 0
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if not href.startswith("http"):
                continue
            host = urlparse(href).netloc.lower()
            if any(b in host for b in bad_hosts):
                continue
            score = 1
            if any(g in host for g in good_hints):
                score += 5
            if re.search(r"/(job|jobs|careers|career|o|postings|requisition|apply)", href, re.I):
                score += 2
            low_host = host.lower()
            if any(x in low_host for x in ("microsoft.com", "gene.com")) and "/careers" not in href and "/jobs" not in href:
                score = 1
            if score > best_score:
                best, best_score = href, score
        return best if best_score >= 4 else ""
    except Exception:
        return ""


def sync_visa_lane(aplyr_fetch: Any, errors: list | None = None) -> dict:
    """Check a small batch of out-of-Canada roles and keep ONLY explicit visa-sponsorship wins.

    Strict policy:
      * Never include a role because a company has historically sponsored H-1B visas.
      * Include only if the actual posting text explicitly confirms visa sponsorship
        and does not require citizenship / security clearance.
      * If this strict check has no confirmed roles, the visa lane is simply empty.
    """
    from .fetch_posting import fetch_posting

    if not aplyr_fetch or not aplyr_fetch.ok:
        return {"checked": 0, "confirmed": 0, "confirmed_total": _visa_confirmed_total(), "message": "Aplyr unavailable"}
    checked_before = _visa_checked_ids()
    # SourceFetch already parsed the Aplyr JSON into normalized jobs.
    candidates = [j for j in aplyr_fetch.jobs if is_relevant_canada_job(j)]
    candidates = [j for j in candidates if j.get("id") not in checked_before]
    # Prefer analytical/data/quant roles, newest first, and keep each sync bounded.
    candidates.sort(key=lambda j: (0 if j.get("field") in {"data", "finance"} else 1, j.get("posted_at") or ""), reverse=False)
    candidates = sorted(candidates, key=lambda j: (j.get("posted_at") or ""), reverse=True)
    candidates = [j for j in candidates if j.get("field") in {"data", "finance"}] + \
                 [j for j in candidates if j.get("field") not in {"data", "finance"}]
    batch_limit = int(os.environ.get("RADAR_VISA_BATCH", "24"))
    batch = candidates[:batch_limit]
    usage_tot: dict[str, Any] = {}
    checked = 0
    confirmed = 0
    for job in batch:
        checked += 1
        employer_url = _resolve_aplyr_employer_url(job["url"])
        result = None
        post = None
        posting_fetched = False
        if employer_url:
            post = fetch_posting({"id": job["id"], "url": employer_url})
            if post.ok:
                posting_fetched = True
                verify = llm.verify_visa_job(job, post.text)
                if verify:
                    u = verify.get("usage") or {}
                    for k in ("prompt_tokens", "completion_tokens", "cost", "calls"):
                        usage_tot[k] = usage_tot.get(k, 0) + (1 if k == "calls" else float(u.get(k, 0) or 0))
                    job["employer_url"] = employer_url
                    job["posting"] = post
                    result = verify
        if result is None and posting_fetched:
            # Posting was readable but the LLM failed transiently — leave unchecked so a later sync retries.
            continue
        status = "unclear"
        if result:
            status = result["visa_sponsorship"]
            cit = result["requires_citizenship"]
            if status == "confirmed" and cit is False and result.get("visa_evidence"):
                # Confirmed sponsorship from a verbatim posting quote, no citizenship requirement: include in the feed.
                confirmed += 1
                job["url"] = employer_url or job["url"]
                job["canonical_url"] = canonical_url(job["url"])
                job["id"] = make_job_id(job["url"], "aplyr", job.get("source_id", ""))
                job["source"] = "aplyr"
                job["country"] = "US"
                job["sponsorship"] = "confirmed"
                job["eligibility"] = "eligible"
                job["visa_evidence"] = result.get("visa_evidence") or ""
                job["terms"] = ["Summer 2027"]
                db.upsert_jobs([job], "aplyr")
                score = {k: result[k] for k in ("id", "score", "category", "reason", "strengths", "gaps", "summer_term")}
                db.save_scores([score], llm.model_name())
                db.save_description(job["id"], post.text, post.html, "ok", post.meta, post.updates)
        db.visa_check_record(job, status, result, employer_url)
    total = _visa_confirmed_total()
    msg = (f"Strict visa check: {confirmed} new confirmed role(s); {total} outside Canada live."
           if total else
           "No role outside Canada has explicit visa sponsorship yet. Roles that only have a company's H-1B history or need citizenship are never included.")
    return {"checked": checked, "confirmed": confirmed, "confirmed_total": total, "usage": usage_tot, "message": msg}


def _visa_checked_ids() -> set[str]:
    try:
        return db.visa_checked_ids()
    except Exception:
        return set()


def _visa_confirmed_total() -> int:
    try:
        return db.visa_confirmed_total()
    except Exception:
        return 0


# ---------------------------------------------------------------------------
# Background scheduler
# ---------------------------------------------------------------------------

_scheduler_started = False


def start_scheduler() -> None:
    global _scheduler_started
    if _scheduler_started:
        return
    _scheduler_started = True
    interval = max(2, SYNC_INTERVAL_MINUTES) * 60

    def loop():
        # Give the web server a moment to bind, then sync immediately.
        time.sleep(3)
        last = db.get_meta("last_sync", None)
        if not last or _needs_initial_sync():
            trigger_sync("initial")
        next_due = time.time() + interval
        while True:
            time.sleep(15)
            if time.time() >= next_due:
                next_due = time.time() + interval
                trigger_sync("schedule")

    threading.Thread(target=loop, name="radar-scheduler", daemon=True).start()


def _needs_initial_sync() -> bool:
    try:
        rows = db.get_active_jobs("CA")
        return len(rows) == 0
    except Exception:
        return True


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run an Intern Radar sync")
    parser.add_argument("--no-hydrate", action="store_true")
    parser.add_argument("--no-visa", action="store_true")
    parser.add_argument("--hydrate-limit", type=int, default=None)
    parser.add_argument("--reason", default="cli")
    args = parser.parse_args()
    db.init_db()
    out = run_sync(reason=args.reason, hydrate=not args.no_hydrate, visa=not args.no_visa,
                   hydrate_limit=args.hydrate_limit)
    print(json.dumps(out, indent=2, default=str))
