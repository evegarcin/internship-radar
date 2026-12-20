# Radar — live Summer 2027 internships, personalized by resume

A local, self-updating internship monitor that **anyone can use**: upload a resume (PDF, DOCX, TXT or MD) and Radar builds a grounded candidate profile, LLM-scores ~500 live Summer 2027 roles against it, ranks them by **match + recency**, shows **pay on every listing**, and verifies that postings are **still open** before and after they enter the feed.

Radar ships with a generic anonymised demo profile so it works out of the box. Upload any resume (PDF, DOCX, TXT or MD) to get your own personalized matches; candidates can be switched, rescored and removed from the profile modal. No real resume is committed to this repository.

![Radar feed](docs/screenshot.png)

![Role detail with pay and verified-open status](docs/detail.png)

![Upload a resume for personalized matches](docs/upload.png)

**Running locally at [http://127.0.0.1:8000](http://127.0.0.1:8000)** (start/restart with `./run.sh`).

---

## What it does

- **Multi-candidate resume upload** — drop in a PDF/DOCX/TXT/MD resume, optionally add target roles, preferred locations and notes. An LLM extracts a structured, grounded profile; a background worker scores every active role against that candidate in about a minute with real progress shown on screen. Each candidate has their own feed, saved/applied list and resume; switch candidates from the profile modal or remove an uploaded candidate (deletes their file, profile and scores).
- **Continuous monitoring** — rescans every **10 minutes** (configurable) and with the **Refresh feed** button. Watch sources:
  - **Canadian Internships 2027** (`coawp-com/Canadian-Internships-2027`) — all fields, refreshed upstream ~every 2 hours.
  - **Open Tech Internships 2027** (`dreamworkhq/Open-Tech-Internships-2027`) — Canadian roles from the international JSON plus pay from their Canada markdown table.
  - **Simplify / Pitt CSC** (`SimplifyJobs/Summer2027-Internships`) — README table, Canadian rows.
  - **LinkedIn Jobs** — public guest job-search cards (no login), rotated keyword queries across data, finance, software, actuarial, product and marketing internships.
  - **Aplyr Summer 2027** (`aplyr/Summer2027-Internships`) — used only as candidates for the strict outside-Canada visa lane.
- **Live posting validation** — every feed role is periodically re-checked against its real employer posting/ATS. Workday, Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Dayforce, LinkedIn, Phenom and JSON-LD pages are understood. ATS `404/410` or explicit "no longer accepting applications / position filled" pages mark a role **closed** and remove it from every candidate's feed. Network errors, rate limits and bot walls stay **unknown** (shown as "Check posting"), never falsely closed. Cards show **Verified open · 2h ago** or **Check posting**; the detail view shows the full status and note.
- **Pay on every listing** — each card has a pay item next to the match score: either a real figure from the job board or posting (normalized to compact forms like `$24–30/hr`, `$62K–74K/yr`, `CA$45–48/hr`, `$1,125–1,375/wk`) or **“Pay not disclosed”** when the employer states no figure. Pay is never estimated or invented. Validation fetches the posting anyway, so it doubles as hydration and pay extraction. The detail view shows pay with its source (listing vs posting) and offers a direct apply link.
- **LLM matching with candidate-relative calibration** — the built-in demo feed uses a statistics-focused rubric; uploaded candidates get a generic rubric anchored to their own field, skills, level, target interests and constraints (a CS student's software role can score 90+; a stats student's data role can too; unrelated fields stay low). Each role gets a 0–100 score, category, one-sentence reason, two strengths and one gap.
- **Ranking with match + recency** — default order is **82% match + 18% freshness** (freshness = 100 today → 0 after 22 days). A server-side guardrail applies **−4** when every listed term is 8+ months and **−8** when every option is 12+ months, so long placements don't crowd out summer roles. Existing 4-month streams are unchanged. You can re-sort by pure match or newest.
- **Canada first, visa rules strict** — Canadian roles never need sponsorship. Outside Canada, a role is included only when the actual posting explicitly confirms visa sponsorship, the quote is verifiable in the posting text, and no citizenship/security clearance is required. Historical H-1B sponsorship alone never qualifies; U.S.-citizenship-only roles are always excluded.
- **Role detail slide-over** — full cleaned posting text, apply link, pay, verification status, LLM fit analysis, strengths/gaps, eligibility note, deadlines, source and duplicate-tracker count. If an ATS blocks automated reading, the panel shows a structured snapshot plus the original posting link.
- **Search, filters, saved/applied tracker** — search by title/company/skill/location, filter by category, strength, location (including Nova Scotia / remote / outside Canada), sort by best overall / match / newest; per-candidate saved and applied lists persisted in SQLite.

---

## Jobs: where they come from (and what doesn't work)

| Source | Method | Refresh | Notes |
| --- | --- | --- | --- |
| Canadian Internships 2027 | Public `listings.json` on GitHub | Upstream ~2h; Radar every 10 min | Broadest Canadian source (~1,650 raw listings, ~395 relevant) |
| Open Tech Internships 2027 | Public JSON + `international/canada.md` | Frequently upstream | Adds roles not on coawp; markdown `Pay` column enriches 30+ roles |
| Simplify / Pitt CSC | Public README table | Daily+ upstream | Adds RBC/BMO/KPMG/Capital One etc. not yet on coawp |
| LinkedIn Jobs | Public guest job-search cards (`/jobs-guest/jobs/api/seeMoreJobPostings/search`) | Every sync, 5 rotated keyword queries (configurable) | Adds direct LinkedIn roles (e.g. Tower Research, BNP Paribas, Lyft pay, PartnerRe weekly pay). LinkedIn rate-limits bursts; 429s are skipped gracefully. Posting text fetched from public job view pages. |
| Aplyr Summer 2027 | Public JSON | Daily upstream | US roles used **only** for the strict visa lane, never as a direct feed source |

**Indeed:** not scraped. Indeed returns `403` / bot challenges to automated requests from this environment, has retired its public job-search API, and its `robots.txt` disallows `/viewjob` for generic crawlers. We do not bypass access controls. If you have a licensed Indeed feed/API key, it can be added as a source adapter.

**Levels.fyi:** direct programmatic access is blocked here too — requests and headless Chrome receive `405 Human Verification` (AWS WAF) or CloudFront `403`, and their proper API requires credentialed access. Pay is instead pulled from postings and from sources that publish it (LinkedIn cards, Dreamwork's pay table). If Levels.fyi grants/API access is added later, it can plug in as another pay/source adapter.

### Pay coverage & honesty

Employers do not always publish intern pay. Radar shows **"Pay not disclosed"** rather than making up a number. Pay comes from:

1. **Listing pay** — LinkedIn salary cards, Dreamwork's Canada pay column, Aplyr pay strings.
2. **Posting pay** — every fetched employer posting is scanned by a conservative parser for salary/wage/stipend ranges with a pay cue and period, rejecting revenue, funding, market-size, awards and other non-pay dollar figures. Figures are normalized (e.g. `$22.70–30.60/hr`, `$70K–85K/yr`, `CA$42.9K–56.5K/yr`, `$5,000/mo`).
3. Hydration + validation fetch postings in the background and on click, so pay coverage grows as roles are checked. Pay is shown **alongside** the match score and rank; it is not folded into the match score (the score reflects fit, not compensation).

---

## Quick start

```bash
python3 -m pip install -r requirements.txt   # Flask, requests, bs4, dotenv, pypdf, python-docx
./run.sh                                      # first run does an initial sync if data/radar.db is absent
# open http://127.0.0.1:8000
```

`.env` is already populated locally with an OpenRouter key and is **git-ignored / chmod 600**. To change provider/model:

```dotenv
OPENROUTER_API_KEY=sk-or-v1-...
OPENROUTER_MODEL=deepseek/deepseek-v4-flash
```

| Variable | Default | Purpose |
| --- | --- | --- |
| `OPENROUTER_API_KEY` | — | Required for LLM scoring and resume extraction |
| `OPENROUTER_MODEL` | `deepseek/deepseek-v4-flash` | OpenRouter chat model |
| `RADAR_SYNC_MINUTES` | `10` | Scheduler interval (min 2) |
| `RADAR_HYDRATE_LIMIT` | `90` initial / `20` incremental | Top postings pre-fetched per sync |
| `RADAR_VALIDATE_LIMIT` | `80` initial / `35` incremental | Live posting checks per sync |
| `RADAR_VISA_LANE` | `1` | `0` skips outside-Canada checks |
| `RADAR_VISA_BATCH` | `24` | Outside-Canada candidates verified per sync |
| `RADAR_LINKEDIN_QUERIES` | `5` | LinkedIn guest queries per sync (rotates through 10) |
| `RADAR_DB_PATH` | `data/radar.db` | SQLite location |
| `PORT` | `8000` | Local web port |

One-off CLI sync: `python3 -m radar.pipeline` (flags: `--no-visa`, `--no-hydrate`, `--hydrate-limit N`).

---

## How it works

```
 Trackers (coawp / dreamwork+pay / simplify / LinkedIn guest cards)
            │                         Aplyr (US) ──► strict visa lane only
            ▼                                      (explicit sponsorship + quote, no citizenship)
 normalize → Summer-2027 prefilter → upsert SQLite (source-priority metadata, URL canonicalization)
            │
            ▼
 LLM scoring for default demo candidate (global jobs cache + user_scores['default'])
            │
            ▼
 Uploaded candidates: profile extraction → per-candidate system prompt → background worker
 scores every active feed-eligible role → user_scores[candidate, job]
            │
            ▼
 Hydration: fetch top postings (Workday, Greenhouse, Lever, Ashby, SmartRecruiters, Workable,
 Dayforce, LinkedIn, Phenom/microdata, JSON-LD) → clean text → extract pay
            │
            ▼
 Validation: re-fetch a rotating batch of feed postings → open / closed / unknown
   closed = ATS 404/410 or explicit closed page → hidden from every candidate feed
   open   = also caches description + pay; unknown = transient error/rate limit/bot wall
            │
            ▼
 Flask API + responsive single-page UI (feed, upload modal, candidate switcher, detail slide-over)
```

### Resume upload pipeline

1. **Validate** extension (`.pdf`, `.docx`, `.txt`, `.md`), size (≤ 8 MB), non-empty, and duplicate SHA-256 (re-uploading the same file just switches to the existing candidate).
2. **Extract text** — `pypdf` for PDF (detects encrypted/image-only PDFs with a clear error), `python-docx` paragraphs + tables for DOCX, UTF-8/UTF-16/Latin-1 fallback for TXT/MD.
3. **LLM profile extraction** (`radar/llm.py: extract_resume_profile`) returns grounded JSON: name, contact, headline, location, summary, education, skills groups, projects, experience, leadership and matcher `fit_notes`. Never invents missing facts.
4. **Normalize** (`radar/candidates.py: normalize_profile`) into the stable schema the UI and scorer use; initials, fallbacks and skill categories are handled server-side. Optional user preferences (target roles, preferred locations, notes) are stored separately, never mixed into resume facts.
5. **Save locally** — resume file under `data/uploads/<candidate-id>.<ext>` (chmod 600), profile/preferences in SQLite. Original filenames are sanitized.
6. **Background scoring** — one daemon worker per candidate scores every active feed-eligible role in batches of 12 (4 concurrent batches), writes to `user_scores`, reports `scoring_scored / scoring_total` progress. Interrupted jobs resume on app restart. If the LLM fails, the candidate shows a clear error with **Retry scoring**; already scored roles are kept.
7. **Candidate switching** — each candidate has independent feed, saved/applied state and resume. The profile modal lists all candidates on this Mac with add/switch/remove controls; removing deletes `user_scores`, saved state, the profile row and the uploaded file.

Privacy: resumes never leave the Mac. LLM scoring receives only the compact profile block built from the extracted profile + stated preferences + role metadata. The resume file itself is never sent to the LLM. Profile extraction sends resume text for parsing; outside-Canada visa verification sends posting text (not resumes).

### Scoring prompts

- **Default demo candidate (built-in):** statistics-focused rubric in `radar/llm.py` (`DEFAULT_SYSTEM_PROMPT`) for a generic second-year Statistics profile; the demo profile contains no real personal or contact information.
- **Uploaded candidates:** `build_generic_scoring_prompt()` in `radar/llm.py` — same JSON schema and discriminating bands (88–97 exceptional → 0–29 poor), but calibration is relative to the candidate's own field, skills, level, interests, preferred locations and constraints. For example a CS/software candidate can score 80–95 on software engineering intern roles; a stats candidate can score 80–90 on data roles; unrelated fields stay under 45. Clear barriers (MBA/PhD-only, 2+ years experience, CPA/actuarial exams, citizenship/clearance) still lower scores. `radar/candidates.py: build_profile_block` builds the compact block.

### Ranking

```
freshness = max(0, 100 − age_days × 4.5)        # 100 today → 0 after 22 days
term_adjusted_match = match − 4 (all terms ≥ 8 months) − 8 (all terms ≥ 12 months)
rank_score = 0.82 × term_adjusted_match + 0.18 × freshness
```

Displayed score, band, ranking and summaries all use the same term-adjusted match. Term lengths are parsed from coawp's structured data and inferred from titles like `(4–8 months)` / `12 Months` for other sources.

### Dedupe & canonical metadata

- Canonical URL keys collapse Greenhouse `gh_jid`/embed/branded variants, SmartRecruiters slugs, Workable shortcodes, Lever `/apply`, Ashby `/application`, LinkedIn job IDs, Workday case/locale variants and tracking params.
- Source priority for a canonical posting is `coawp > dreamwork > simplify > linkedin > aplyr`, so cross-listed roles don't flip-flop metadata or re-score every sync.
- Display-level dedupe collapses same-company/same-title/same-city mirrors and exposes `duplicate_count` + `also_listed`.

### Strict visa lane (outside Canada)

1. Aplyr roles must have `sponsorsH1B` history, no `noSponsorship`, no `usCitizenship`, and a relevant Summer 2027 title.
2. Resolve the Aplyr page's employer ATS URL, fetch the real posting, send the text to the LLM.
3. Require `visa_sponsorship = "confirmed"`, `requires_citizenship = false`, and a **verbatim quote verified by normalized substring matching** against the posting text. Missing/invalid quote → `unclear` → excluded.
4. `not_offered`, `unclear`, U.S.-citizenship/clearance roles and company-history-only guesses are never included. The tab honestly explains when no role has confirmed sponsorship.

### Posting fetchers

`radar/fetch_posting.py` tries Workday CXS → Greenhouse → Lever → Ashby → SmartRecruiters → Workable → Dayforce → LinkedIn → iCIMS → generic schema.org JSON-LD / Phenom / SuccessFactors microdata. Workday returns clean location, posting date and deadlines. Failures cache for 6 hours when hydrated; validation records `open` / `closed` / `unknown` with notes.

### Validation rules

| Evidence | Status |
| --- | --- |
| ATS API/page returns 404/410, missing Lever posting, LinkedIn closed page, or explicit "no longer accepting applications / position filled / posting closed" | `closed` — removed from every feed |
| Posting fetch succeeds and has no closed language | `open` — card shows **Verified open · time** |
| Timeout, 5xx, 403/429 bot wall, unparseable page, iCIMS 504 | `unknown` — **Check posting**, never silently removed |
| Not yet checked | `unchecked` — **Check posting**, queued by priority (highest match first) |

Validation batches rotate by score and last-checked time every sync. Opening a role also hydrates and can mark it closed immediately.

---

## Project layout

```
.
├── app.py                    Flask API, candidate routes, static hosting
├── radar/
│   ├── profile.py            Generic anonymised demo profile + compact prompt block
│   ├── sources.py            5 sources, normalizers, prefilter, LinkedIn parser, pay enrichment
│   ├── pay.py                Conservative pay extraction + listing-pay normalization
│   ├── textutil.py           URL canonicalization, location cleanup, dedupe, ranking helpers
│   ├── db.py                 SQLite schema/migrations, candidates, user_scores, validation, feed
│   ├── fetch_posting.py      ATS + LinkedIn adapters, HTML→text, hydration, validation
│   ├── candidates.py         Resume parsing, profile normalization, worker scoring, upload/delete
│   ├── llm.py                OpenRouter client, default + generic scoring prompts, resume extraction, visa check
│   └── pipeline.py           Sync orchestrator, scheduler, CLI
├── static/
│   ├── index.html            Shell, SVG sprite, profile/upload/sources/how modals
│   ├── styles.css            iOS-style light pink design system (SF-style type, frosted glass, rose accents), responsive
│   ├── app.js                Feed, upload flow, candidate switching, detail, polling, validation/pay UI
│   └── favicon.svg
├── data/
│   ├── radar.db              SQLite (git-ignored)
│   └── uploads/              Uploaded resumes (git-ignored, chmod 600)
├── docs/                     README screenshots
├── tests/test_radar.py       20 offline tests (no network/LLM)
├── run.sh                    Install-if-needed → initial sync if fresh → serve
├── requirements.txt
├── .env                      Local secrets (git-ignored, chmod 600)
└── .env.example
```

### SQLite tables

- `jobs` — canonical role metadata, pay (`salary`, `salary_source`), posting text/meta, legacy/global score cache, validation (`validation_status`, `validated_at`, `validation_note`), visa evidence, eligibility
- `job_sources` — which trackers currently list each job (drives `active`)
- `candidates` — resumes on this Mac: extracted profile JSON, preferences, resume path/hash, scoring status/progress
- `user_scores` — per-candidate LLM results keyed `(candidate_id, job_id)`
- `candidate_job_state` — per-candidate saved/applied flags
- `visa_checks` — verified outside-Canada candidates
- `sync_runs` / `meta` — sync history, source health, cumulative LLM usage

### API

| Method | Route | Description |
| --- | --- | --- |
| `GET` | `/api/feed?candidate_id=` | Ranked, deduped feed for a candidate (defaults to the built-in demo profile) + summary, candidate, candidates list, sync state |
| `GET` | `/api/status?candidate_id=` | Lightweight polling: global sync, candidate scoring progress, summary, version |
| `GET` | `/api/jobs/<id>?candidate_id=` | Full role detail for that candidate; hydrates posting, pay, validation |
| `PATCH` | `/api/jobs/<id>/state` | `{ saved / applied, candidate_id }` |
| `GET` | `/api/profile?candidate_id=` | Extracted profile + preferences + candidate list |
| `GET` | `/api/candidates` | All candidates (public fields) |
| `POST` | `/api/candidates/upload` | Multipart `resume` + optional `name`, `role_interests`, `preferred_locations`, `notes` → 201 candidate, scoring starts |
| `DELETE` | `/api/candidates/<id>` | Remove candidate, scores, saved state and uploaded resume (built-in demo protected) |
| `POST` | `/api/candidates/<id>/retry` | Retry failed/incomplete scoring |
| `GET` | `/api/candidates/<id>/resume` | Serve that candidate's stored resume |
| `POST` | `/api/sync` | Trigger background sync (409 if already running) |
| `GET` | `/api/activity` | Recent sync runs + source health |
| `GET` | `/api/resume.pdf` | Backwards-compatible alias for the default candidate's resume (404 if none stored) |
| `GET` | `/api/health` | Liveness + candidate count |

---

## Tests

```bash
python3 -m pytest -q   # 20 passed
```

Covers URL canonicalization, location cleanup & false-positive rejection (U.S./Dutch locations), title/length parsing, term guardrails, ranking, source prefiltering, visa-candidate parsing, LinkedIn card parsing (incl. pay), Dreamwork pay table enrichment, pay extraction & normalization, closed-phrase detection, resume text extraction and profile normalization/prompt building.

---

## Notes & limitations

- **Local-first & no auth:** the server binds `127.0.0.1` only. Candidate IDs are stored in `localStorage` and sent as query/body params; this is designed for one Mac, not multi-tenant public hosting. Anyone using this browser profile/Mac can see candidates in the switcher; removing an uploaded candidate deletes their local file and scores.
- **Pay disclosure:** many Canadian postings (especially large-bank co-ops) do not publish pay; those show "Pay not disclosed". Coverage improves as postings are hydrated/validated and as listing sources expose pay.
- **Indeed / Levels.fyi:** blocked to automated access as described above; not scraped or bypassed.
- **LinkedIn:** public guest cards are rate-limited. Radar rotates 5 of 10 keyword queries per sync and skips 429s; posting detail/validation can occasionally be rate-limited and then stays "Check posting".
- **Tracker dependence:** roles not listed by the five sources won't appear until upstream adds them or another adapter is added.
- **Scoring basis:** batch scoring uses title, company, location, term, length and function + the candidate's profile summary (full posting text is not sent to every-score to keep ~500 roles per candidate cheap). Always read the posting before applying.
- **Demo data:** the built-in candidate is a generic Statistics profile with no real personal details. Your own resumes stay local under `data/uploads/` (git-ignored); nothing is committed or sent anywhere except the extracted profile summary used for LLM scoring.
- **Cost:** one candidate scoring pass over ~530 roles costs roughly **$0.013** with `deepseek/deepseek-v4-flash`, plus a few tenths of a cent for resume extraction. Syncs with no new roles spend $0 on scoring; strict visa checks cost a fraction of a cent each. Cumulative spend is shown in Sources & sync log.
