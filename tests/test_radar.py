"""Fast, offline tests for Radar's pure logic (no network / LLM calls)."""
from __future__ import annotations

import os
import sys
from datetime import date

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from radar.sources import (  # noqa: E402
    infer_lengths_from_title,
    is_canadian_location,
    is_relevant_canada_job,
    parse_aplyr,
    parse_coawp,
    parse_dreamwork,
    parse_simplify,
)
from radar.textutil import (  # noqa: E402
    adjust_match_score,
    base_title,
    canonical_url,
    dedupe_job_rows,
    normalize_location,
    rank_score,
)


# ---------------------------------------------------------------------------
# URL canonicalisation / dedupe
# ---------------------------------------------------------------------------

def test_canonical_url_collapses_greenhouse_variants():
    assert canonical_url("https://boards.greenhouse.io/embed/job_app?token=8496320&utm_source=Simplify") == "greenhouse:8496320"
    assert canonical_url("https://job-boards.greenhouse.io/brave/jobs/8412532?utm_source=x") == "greenhouse:8412532"
    assert canonical_url("https://www.fanduel.careers/open-positions?gh_jid=8496320") == "greenhouse:8496320"


def test_canonical_url_strips_tracking_and_locale():
    u = "https://rbc.wd3.myworkdayjobs.com/en-US/RBCEARLYTALENT1/job/Toronto/XMLNAME-2027_R-1?utm_source=x"
    assert canonical_url(u) == "https://rbc.wd3.myworkdayjobs.com/rbcearlytalent1/job/toronto/xmlname-2027_r-1"
    assert canonical_url("https://jobs.lever.co/mirego/a23beae1/apply?utm_source=Simplify") == "https://jobs.lever.co/mirego/a23beae1"
    assert canonical_url("https://jobs.smartrecruiters.com/Klick1/744000167004377-associate?oga=true") == "smartrecruiters:klick1:744000167004377"
    assert canonical_url("https://apply.workable.com/j/61D0F5E0CF") == "workable:61D0F5E0CF"


def test_location_normalisation_and_north_america_safety():
    assert normalize_location("RBC CENTRE, 155 WELLINGTON ST W:TORONTO") == ("Toronto, ON", "ON")
    assert normalize_location("TORONTO, Ontario, Canada") == ("Toronto, ON", "ON")
    assert normalize_location("Vancouver, British Columbia, Canada") == ("Vancouver, BC", "BC")
    assert normalize_location("Markham, ON,CA") == ("Markham, ON", "ON")
    assert normalize_location("Canada (Hybrid)") == ("Canada", "")
    assert normalize_location("Remote (Canada)") == ("Remote — Canada", "")
    assert normalize_location("419 Notre Dame St, Belle River, ON N8L 0P8, Canada") == ("Belle River, ON", "ON")
    assert is_canadian_location("Eindhoven, NB, Netherlands") is False


def test_infer_lengths_from_title():
    assert infer_lengths_from_title("2027 CFO, Summer AI & Data Scientist Intern (12 Months)") == [12]
    assert infer_lengths_from_title("Data Analyst Intern (4-8 months)") == [4, 8]
    assert infer_lengths_from_title("Data Analyst Intern (4, 8, 12 Months)") == [4, 8, 12]
    assert infer_lengths_from_title("2027 Summer Intern (4-16 Months)") == [4, 8, 12, 16]
    assert infer_lengths_from_title("Data Analyst Intern - Summer 2027") == []
    assert infer_lengths_from_title("Software Engineering Intern (2027)") == []
    assert infer_lengths_from_title("Intern (May 2027, 8 months)") == [8]


def test_canadian_location_rejects_us_and_dutch_false_positives():
    assert is_canadian_location("Toronto, ON, Canada")
    assert is_canadian_location("Montreal, QC")
    assert is_canadian_location("Remote in Canada")
    assert is_canadian_location("Saint John, NB")
    assert is_canadian_location("St. John's, NL")
    assert not is_canadian_location("Richmond, VA")
    assert not is_canadian_location("Bellevue, Washington")
    assert not is_canadian_location("Eindhoven, NB, Netherlands")
    assert not is_canadian_location("Rotterdam, NL")
    assert not is_canadian_location("The Hague - NL")


def test_base_title_removes_term_noise():
    assert base_title("2027 Summer - ECCO, Data Scientist Intern (4 Months)") == "ecco data scientist"
    assert base_title("Data Scientist Intern") == "data scientist"
    assert base_title("Health Economics & Pricing, Intern") == "health economics pricing"
    assert base_title("Health Economics and Pricing, Co-op") == "health economics pricing"


def test_dedupe_prefers_best_score_and_collapses_cross_source_duplicates():
    rows = [
        {"id": "a", "source": "coawp", "company": "Royal Bank of Canada", "title": "Data Analyst Intern - CLAO",
         "primary_location": "Toronto, ON", "match_score": 82, "url": "u1", "lengths": [4], "first_seen_at": "x"},
        {"id": "b", "source": "simplify", "company": "RBC", "title": "Data Analyst Intern - CLAO - 8 Months",
         "primary_location": "Toronto, ON", "match_score": 80, "url": "u2", "lengths": [], "first_seen_at": "x"},
        {"id": "c", "source": "coawp", "company": "Qualcomm", "title": "Deep Learning Research, Intern",
         "primary_location": "Markham, ON", "match_score": 85, "url": "https://careers.qualcomm.com/careers/job/446721913898", "lengths": [4], "first_seen_at": "x"},
        {"id": "d", "source": "simplify", "company": "Qualcomm", "title": "Deep Learning Research Intern",
         "primary_location": "Markham, ON", "match_score": 62, "url": "https://qualcomm.eightfold.ai/careers/job/446721913898", "lengths": [], "first_seen_at": "x"},
    ]
    out = dedupe_job_rows(rows)
    assert {r["id"] for r in out} == {"a", "c"}
    a = next(r for r in out if r["id"] == "a")
    assert a["duplicate_count"] == 1
    assert a["also_listed"][0]["source"] == "simplify"


# ---------------------------------------------------------------------------
# Ranking formula
# ---------------------------------------------------------------------------

def test_rank_score_blends_match_and_freshness():
    today = date(2026, 12, 19)
    fresh_80 = rank_score(80, "2026-12-19", today)
    stale_80 = rank_score(80, "2026-11-19", today)
    stale_88 = rank_score(88, "2026-11-19", today)
    assert fresh_80 == pytest.approx(83.6, abs=0.05)  # 0.82*80 + 0.18*100
    assert fresh_80 > stale_88 > stale_80
    # Freshness reaches zero after 22 days; pure match still counts 82%.
    assert rank_score(100, "2026-11-26", today) == 82.0


def test_term_length_guardrail():
    assert adjust_match_score(88, [4]) == 88
    assert adjust_match_score(88, [4, 8, 12, 16]) == 88
    assert adjust_match_score(88, []) == 88
    assert adjust_match_score(88, [8]) == 84
    assert adjust_match_score(88, [12]) == 80
    assert adjust_match_score(88, [16]) == 80
    assert adjust_match_score(88, ["12"]) == 80
    assert adjust_match_score(None, [12]) is None


# ---------------------------------------------------------------------------
# Source parsers / eligibility prefilter
# ---------------------------------------------------------------------------

def _coawp(**over):
    base = {
        "id": "1", "company": "Acme", "title": "Data Analyst Intern", "type": "internship",
        "category": "data_analytics", "field": "data", "terms": ["Summer 2027"], "lengths": [4],
        "locations": ["Toronto, ON"], "work_mode": "unknown", "languages": [], "majors": [],
        "posted": "2026-12-18", "apply_url": "https://example.com/job/1",
    }
    base.update(over)
    return base


def test_coawp_prefilter_keeps_quant_roles_and_drops_noise():
    jobs = parse_coawp([
        _coawp(),
        _coawp(id="2", title="Registered Nurse Intern", category="healthcare", field="science_health"),
        _coawp(id="3", title="Data Analyst Intern", terms=["Winter 2027"]),
        _coawp(id="4", title="Data Scientist Intern", terms=["Winter 2027", "Summer 2027"]),
        _coawp(id="5", title="HR Intern", category="human_resources", field="business"),
        _coawp(id="6", title="Actuarial Analyst Intern", category="actuarial_insurance", field="finance"),
        _coawp(id="7", title="PhD Machine Learning Intern", terms=["Summer 2027"]),
    ])
    relevant = [j["title"] for j in jobs if is_relevant_canada_job(j)]
    assert relevant == ["Data Analyst Intern", "Data Scientist Intern", "Actuarial Analyst Intern"]
    assert jobs[0]["primary_location"] == "Toronto, ON"
    assert jobs[0]["work_mode"] == ""


def test_dreamwork_picks_canadian_location_from_multi_location_role():
    data = {"listings": [{
        "id": "x", "title": "Software Engineering Intern (2027)", "company": "Databricks",
        "location": "Bellevue, Washington; Mountain View, California; Vancouver, Canada",
        "locationCountryCode": "CA", "remoteType": None, "postedAt": "2026-12-18T00:00:00Z",
        "url": "https://databricks.com/company/careers/open-positions/job?gh_jid=6865687002",
    }, {
        "id": "nl", "title": "Intern Software Developer", "company": "Kinaxis",
        "location": "Rotterdam, NL", "locationCountryCode": "NL", "remoteType": None,
        "postedAt": "2026-12-18T00:00:00Z", "url": "https://example.com/nl",
    }]}
    jobs = parse_dreamwork(data)
    assert len(jobs) == 1
    assert jobs[0]["primary_location"] == "Vancouver, BC"
    assert jobs[0]["province"] == "BC"


def test_simplify_parser_reads_table_and_filters_non_canadian_rows():
    md = """
<tr>
<td>🔥 <strong><a href="https://simplify.jobs/c/Acme">Acme</a></strong></td>
<td>Data Analyst Intern 🎓</td>
<td>Toronto, ON, Canada<br>Vancouver, BC, Canada</td>
<td><a href="https://job-boards.greenhouse.io/acme/jobs/12345?utm_source=Simplify">Apply</a></td>
<td>2d</td>
</tr>
<tr>
<td>↳</td>
<td>Data Scientist Intern</td>
<td>Richmond, VA</td>
<td><a href="https://job-boards.greenhouse.io/acme/jobs/99999">Apply</a></td>
<td>0d</td>
</tr>
<tr>
<td><a href="https://simplify.jobs/c/Beta">Beta</a></td>
<td>Business Analyst Co-op</td>
<td>Remote in Canada</td>
<td><a href="https://jobs.lever.co/beta/uuid/apply">Apply</a></td>
<td>5d</td>
</tr>
"""
    jobs = parse_simplify(md, today=date(2026, 12, 19))
    assert len(jobs) == 2
    acme, beta = jobs
    assert acme["company"] == "Acme" and acme["title"] == "Data Analyst Intern"
    assert acme["advanced_degree"] is True
    assert acme["locations"] == ["Toronto, ON", "Vancouver, BC"]
    assert acme["posted_at"] == "2026-12-17"
    assert beta["company"] == "Beta" and beta["primary_location"] == "Remote — Canada"
    assert beta["url"] == "https://jobs.lever.co/beta/uuid/apply"
    assert canonical_url(beta["url"]) == "https://jobs.lever.co/beta/uuid"
    assert is_relevant_canada_job(acme) is False  # advanced-degree marker


def test_aplyr_parser_keeps_only_plausible_visa_lane_candidates():
    data = {"open": {
        "a": {"id": "a", "company": "Good Co", "title": "Data Science Intern", "locations": ["Boston, MA"],
              "section": "data", "posted": "2026-12-18", "url": "https://aplyr.ai/jobs/a/x", "sponsorsH1B": True},
        "b": {"id": "b", "company": "No Sponsor", "title": "Data Science Intern", "locations": ["Boston, MA"],
              "section": "data", "posted": "2026-12-18", "url": "https://aplyr.ai/jobs/b/x", "noSponsorship": True},
        "c": {"id": "c", "company": "Citizen Co", "title": "Data Analyst Intern", "locations": ["Reston, VA"],
              "section": "data", "posted": "2026-12-18", "url": "https://aplyr.ai/jobs/c/x", "usCitizenship": True},
        "d": {"id": "d", "company": "Remote Co", "title": "Data Analytics Intern", "locations": ["Remote"],
              "section": "data", "posted": "2026-12-18", "url": "https://aplyr.ai/jobs/d/x", "sponsorsH1B": True},
    }}
    jobs = parse_aplyr(data)
    assert [j["company"] for j in jobs] == ["Good Co", "Remote Co"]
    assert jobs[0]["country"] == "US" and jobs[0]["visa_verified"] is False
    assert jobs[1]["primary_location"] == "Remote — US"


def test_flags_on_coawp_roles():
    jobs = parse_coawp([
        _coawp(id="a", title="Data Analyst Intern", terms=["Winter 2027", "Summer 2027"]),
        _coawp(id="b", title="Data Analyst Intern", terms=["Fall 2027"]),
        _coawp(id="c", title="AI/ML Research Intern - PhD", terms=["Summer 2027"]),
    ])
    assert is_relevant_canada_job(jobs[0]) is True
    assert is_relevant_canada_job(jobs[1]) is False
    assert is_relevant_canada_job(jobs[2]) is False


# ---------------------------------------------------------------------------
# Pay, LinkedIn, resume uploads, validation helpers
# ---------------------------------------------------------------------------

def test_pay_extraction_from_posting_text():
    from radar.pay import extract_pay_from_text

    cases = {
        "Pay Range: $22.70 - $30.60 / hour\nApply now": "$22.70–30.60/hr",
        "Hourly Rate:\n$22.70-$30.60\nThis position is for students.": "$22.70–30.60/hr",
        "The base salary range for this role is $70,000 - $85,000 per year.": "$70K–85K/yr",
        "Compensation: $25/hour - $30/hour": "$25–30/hr",
        "Stipend: $5,000 per month": "$5,000/mo",
        "Salary: €40,000 - €50,000 per year": "€40K–50K/yr",
        "Pay: $60K–$80K": "$60K–80K/yr",
        "We offer a competitive salary and great benefits.": "",
        "Our revenue is $11 billion and we raised $50 million in funding.": "",
        "Global investment must quadruple to over $5 trillion annually to stay on track. We offer a salary and benefits.": "",
        "The hourly rate for this position is $17.50 per hour.": "$17.50/hr",
    }
    for text, expected in cases.items():
        assert extract_pay_from_text(text) == expected, text


def test_listing_pay_normalisation():
    from radar.pay import normalize_listing_pay

    assert normalize_listing_pay("$58K–$79K") == "$58K–79K/yr"
    assert normalize_listing_pay("$25–$40/hr") == "$25–40/hr"
    assert normalize_listing_pay("CA$22–30/hr") == "CA$22–30/hr"
    assert normalize_listing_pay("Pay not listed") == ""
    assert normalize_listing_pay("") == ""


def test_linkedin_parser_and_canonical_url():
    from radar.sources import parse_linkedin_html

    html = """
    <ul><li><div class="base-search-card" data-entity-urn="urn:li:jobPosting:4502029783">
      <a class="base-search-card__full-link" href="https://ca.linkedin.com/jobs/view/financial-institutions-intern-at-bnp-paribas-4502029783?trackingId=abc"></a>
      <span class="base-search-card__title"> Financial Institutions Coverage Intern - Summer 2027 </span>
      <h4 class="base-search-card__subtitle"><a>BNP Paribas</a></h4>
      <span class="job-search-card__location">Toronto, Ontario, Canada</span>
      <time datetime="2026-12-17"></time>
      <span class="job-search-card__salary-info">CA$45,000.00 - CA$55,000.00/yr</span>
    </div></li>
    <li><div class="base-search-card" data-entity-urn="urn:li:jobPosting:1234567890">
      <span class="base-search-card__title">Summer Analyst 2029</span>
      <h4 class="base-search-card__subtitle">US Bank</h4>
      <span class="job-search-card__location">New York, NY, United States</span>
    </div></li></ul>
    """
    jobs = parse_linkedin_html(html, query="finance intern")
    assert len(jobs) == 1
    j = jobs[0]
    assert j["source"] == "linkedin" and j["source_id"] == "4502029783"
    assert j["company"] == "BNP Paribas" and j["title"] == "Financial Institutions Coverage Intern - Summer 2027"
    assert j["primary_location"] == "Toronto, ON" and j["terms"] == ["Summer 2027"]
    assert j["salary"] == "CA$45K–55K/yr" and j["salary_source"] == "listing"
    assert canonical_url(j["url"]) == "linkedin:4502029783"
    assert canonical_url("https://ca.linkedin.com/jobs/view/analyst-at-x-4502029783?trackingId=z") == "linkedin:4502029783"
    assert is_relevant_canada_job(j) is True


def test_dreamwork_markdown_pay_enrichment():
    from radar.sources import parse_dreamwork, parse_dreamwork_pay_markdown

    md = """
| **Motorola Solutions** | [Firmware Validation, Co-Op](https://motorolasolutions.wd5.myworkdayjobs.com/Careers/job/Vancouver-Canada/Firmware-Validation--Co-Op_R71836) | Vancouver, Canada | $32K–$46K | 0d |
| **Acme** | [Data Analyst Intern](https://example.com/job/2) | Toronto, Canada |  | 1d |
"""
    pay = parse_dreamwork_pay_markdown(md)
    url = "https://motorolasolutions.wd5.myworkdayjobs.com/Careers/job/Vancouver-Canada/Firmware-Validation--Co-Op_R71836"
    assert pay[canonical_url(url)] == "$32K–46K/yr"
    data = {"listings": [{"id": "x", "title": "Data Analyst Intern", "company": "Acme",
                          "location": "Toronto, Ontario, Canada", "locationCountryCode": "CA",
                          "postedAt": "2026-12-18T00:00:00Z", "url": url}]}
    jobs = parse_dreamwork(data, pay_map=pay)
    assert jobs[0]["salary"] == "$32K–46K/yr" and jobs[0]["salary_source"] == "listing"


def test_closed_posting_phrase_detection():
    from radar.fetch_posting import looks_closed_text

    assert looks_closed_text("Sorry, this job is no longer accepting applications.")
    assert looks_closed_text("This posting has been filled.")
    assert looks_closed_text("We are no longer accepting applications for this position.")
    assert not looks_closed_text("We are not accepting applications from third-party agencies.")
    assert not looks_closed_text("Applications are accepted until January 18, 2027.")


def test_resume_text_and_profile_normalisation(tmp_path):
    from radar.candidates import build_profile_block, extract_resume_text, normalize_profile
    from radar.llm import build_generic_scoring_prompt

    txt = ("Alex Chen\nBSc Computer Science, University of Toronto (expected June 2028)\n"
           "Skills: Python, Java, React, SQL, Git. Experience: Software Engineering Intern at Acme.\n"
           "Projects: Campus navigation app; ML image classifier.\n")
    text = extract_resume_text(txt.encode(), "alex_resume.txt")
    assert "Alex Chen" in text and len(text) > 80
    with pytest.raises(Exception) as ei:
        extract_resume_text(b"tiny", "bad.txt")
    assert "enough text" in str(ei.value)

    raw = {
        "name": "alex chen",
        "headline": "BSc Computer Science · University of Toronto",
        "location": "Toronto, ON",
        "email": "alex@example.com",
        "education": {"school": "University of Toronto", "degree": "BSc Computer Science", "year": "2nd-year undergraduate"},
        "skills": {"programming": ["Python", "Java"], "software": "Git, React", "weird_key": ["Docker"]},
        "projects": [{"name": "Campus app", "bullets": ["Built a React app", "Won hackathon"]}],
        "experience": [{"company": "Acme", "title": "Software Engineering Intern", "dates": "Summer 2026", "bullets": ["Built APIs"]}],
        "leadership": [],
        "fit_notes": "Second-year CS student targeting software engineering internships.",
    }
    prefs = {"target_term": "Summer 2027", "role_interests": "software engineering", "preferred_locations": "Toronto", "notes": ""}
    p = normalize_profile(raw, "Alex Chen", prefs)
    assert p["name"] == "Alex Chen" and p["initials"] == "AC"
    assert p["headline"].startswith("BSc Computer Science")
    assert p["skills"]["programming"] == ["Python", "Java"]
    assert p["skills"]["software"] == ["Git", "React"]
    assert "Docker" in p["skills"]["other"]
    assert p["projects"][0]["name"] == "Campus app"
    block = build_profile_block(p, prefs)
    assert "Alex Chen" in block and "software engineering" in block and "Docker" in block
    assert "Demo Candidate" not in block
    prompt = build_generic_scoring_prompt(block, "Alex Chen", "Summer 2027")
    assert "Alex Chen" in prompt and "Demo Candidate" not in prompt
    assert "software engineering intern role" in prompt  # candidate-relative calibration, not stats-only
