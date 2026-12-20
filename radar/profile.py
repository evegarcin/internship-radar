"""Built-in demo candidate profile used for LLM matching when no resume is uploaded.

This is an anonymised, generic second-year Statistics profile so the app has a
useful default experience on a fresh clone without shipping any real person's
resume or contact details. Upload your own resume in the app for real matches.
"""

PROFILE_VERSION = "demo-stats-summer-2027-v1"

PROFILE = {
    "name": "Demo Candidate",
    "initials": "DC",
    "headline": "BSc Statistics · Demo University '28",
    "location": "Canada",
    "email": "",
    "phone": "",
    "github": "",
    "target_term": "Summer 2027",
    "target_term_short": "Summer '27",
    "work_authorization": "Canada",
    "education": {
        "school": "Demo University",
        "degree": "Bachelor of Science (BSc), Statistics",
        "location": "Canada",
        "expected_graduation": "June 2028",
        "major_gpa": "4.28 / 4.30",
        "cumulative_gpa": "4.19 / 4.30",
        "year": "Second-year student (as of 2026–27)",
        "coursework": [
            "Optimization",
            "Theory of Interest",
            "Data Mining in R",
            "Probability",
            "Economics",
        ],
        "awards": [
            "Merit scholarship (2026) — top second-year Mathematics & Statistics GPA",
        ],
    },
    "skills": {
        "programming": ["R", "Python", "SQL", "MAPLE", "TensorFlow"],
        "statistics": [
            "Regression analysis",
            "Statistical modelling",
            "Hypothesis testing",
            "ANOVA",
            "Model selection",
            "Linear programming",
            "Optimization",
            "Machine learning",
            "Classification & model evaluation",
        ],
        "data": [
            "Data processing",
            "Data visualization",
            "Exploratory data analysis",
            "Analytical reporting",
        ],
        "software": ["Microsoft Excel (proficient)", "Microsoft PowerPoint (advanced)"],
        "languages": ["English", "French (advanced oral proficiency)"],
    },
    "projects": [
        {
            "name": "Business Profit Optimization — Linear Programming (Maple)",
            "bullets": [
                "Worked with a local business to identify profit-maximising production plans and resource allocation.",
                "Interviewed stakeholders to gather product profitability, labour, demand and production-constraint data.",
                "Formulated and solved a linear programming model in MAPLE and evaluated production trade-offs.",
            ],
        },
        {
            "name": "Genome Sequence Analysis — Python",
            "bullets": [
                "Built a Python algorithm to identify candidate start/stop codons in DNA sequences.",
                "Applied algorithmic data processing and quantitative analysis to find relevant genetic regions.",
                "Evaluated classification performance against known sequences.",
            ],
        },
        {
            "name": "Image Classification Model — Python (TensorFlow)",
            "bullets": [
                "Built an interactive image-classification application in Python and TensorFlow.",
                "Processed labelled image datasets, trained classification models and evaluated predictive performance.",
            ],
        },
    ],
    "experience": [
        {
            "company": "Youth STEM Outreach Program",
            "title": "Program Instructor",
            "location": "Canada",
            "dates": "May 2026 – Present",
            "bullets": [
                "Delivered hands-on computer science education to students in Grades 1–9 with instructional teams.",
                "Adapted technical and quantitative activities to varied knowledge levels.",
                "Led girls-focused mathematics and STEM programming and delivered workshops in rural communities.",
            ],
        },
        {
            "company": "Community Ski Race Club",
            "title": "Head Coach",
            "location": "Canada",
            "dates": "Jan 2024 – Present",
            "bullets": [
                "Coordinated club operations, athlete training groups and coaching schedules.",
                "Tracked staff hours and maintained payroll records.",
                "Served as primary contact for athlete families and led athlete development.",
            ],
        },
        {
            "company": "Various Aquatic Facilities",
            "title": "Lifeguard / Swim Instructor",
            "location": "Canada",
            "dates": "Oct 2022 – Apr 2026",
            "bullets": [
                "Monitored aquatic facilities and enforced safety procedures in fast-paced settings.",
                "Planned and delivered individual and group lessons adapted to different skill levels.",
            ],
        },
        {
            "company": "Local Ski Hill",
            "title": "Ski Instructor",
            "location": "Canada",
            "dates": "Jan 2023 – Apr 2025",
            "bullets": [
                "Taught skiing technique, mountain safety and terrain awareness to participants of all ages and abilities.",
            ],
        },
    ],
    "leadership": [
        {
            "org": "STEM Outreach Program",
            "role": "Program Leader",
            "dates": "Jan 2026 – Present",
            "bullets": [
                "Delivered hands-on STEM workshops at rural schools and facilitated engineering design challenges.",
            ],
        },
        {
            "org": "Women in Science Association",
            "role": "Vice President, Communications & Outreach",
            "dates": "Sep 2026 – Present",
            "bullets": [
                "Coordinated outreach among high-school and university students and organised events to increase engagement.",
            ],
        },
        {
            "org": "Undergraduate Mathematics, Statistics & Actuarial Science Society",
            "role": "2nd Year Statistics Representative",
            "dates": "Sep 2026 – Present",
            "bullets": [
                "Represented second-year statistics students and supported academic, social and professional events.",
            ],
        },
    ],
    "fit_notes": """
- Second-year Statistics student with a very strong GPA, strong R/Python/SQL fundamentals, hands-on statistical modelling, ML and linear-programming projects, and excellent communication/teaching/leadership experience.
- No prior data/science internship yet, no actuarial exams listed, and not an MBA/PhD candidate. Penalise roles that explicitly require an advanced degree (MBA/Master's/PhD), 3+ years of relevant experience, a CPA/actuarial designation, or Canadian citizenship/security clearance.
- Available for Summer 2027 (May–August 2027). A 4-month summer placement is ideal. 8-month placements are a moderate concern; 12–16 month placements starting in May conflict with studies and should be scored down unless the posting clearly offers a 4-month summer stream.
- French (advanced oral) is a genuine asset for bilingual Quebec roles. Open to relocating anywhere in Canada.
- Good-fit families (in rough order): data analytics / BI / statistics / data science & ML; actuarial, insurance & risk; quantitative finance, capital markets & investment analytics; business analyst, strategy, consulting & operations analytics; product analytics / product management; technical analyst and software roles only when statistics/data skills are central.
- Strong candidate for roles seeking Statistics, Mathematics, Economics, Data Science, Actuarial Science or related quantitative majors. Roles in nursing, trades, engineering, HR, marketing/communications, sales, design, legal, pure software development or clinical/lab work are weak matches even if titled "intern".
""".strip(),
}


def profile_prompt() -> str:
    """Compact, token-efficient profile block for batch scoring prompts."""
    p = PROFILE
    return f"""{p['name']} — {p['education']['degree']}, {p['education']['school']} (expected {p['education']['expected_graduation']}; currently {p['education']['year']}; GPA {p['education']['cumulative_gpa']}).
Location: {p['location']}; open to relocation anywhere in Canada. Target: {p['target_term']} internship/co-op (May–Aug 2027; 4 months ideal, 8 months okay, 12–16 months a concern). French advanced oral.
Skills: R, Python, SQL, MAPLE, TensorFlow; regression, statistical modelling, hypothesis testing, ANOVA, model selection, linear programming/optimization, machine learning, classification & model evaluation; data processing/visualization/EDA/reporting; Excel, PowerPoint.
Projects: linear-programming profit-optimization project with a local business (Maple, stakeholder interviews); Python genome-sequence analysis; TensorFlow image-classification app.
Experience: youth STEM program instructor (May 2026–present); community ski race club Head Coach (scheduling, payroll, families); lifeguard/swim instructor; ski instructor. Leadership: STEM outreach program leader; Women in Science VP Comms; Statistics society representative.
No prior data internship, no actuarial exams, not an MBA/PhD student. Strong academics, projects, communication and leadership.
Fit priorities: data analytics/BI/statistics/data science/ML > actuarial/insurance/risk > quant finance/investment/capital markets > business analyst/strategy/consulting/ops analytics > product/tech. Nursing, trades, engineering, HR, marketing, sales, design, legal, pure software dev and lab/clinical roles are weak unless data/statistics is central."""


def short_summary() -> dict:
    p = PROFILE
    return {
        "name": p["name"],
        "initials": p["initials"],
        "headline": p["headline"],
        "location": p["location"],
        "email": p["email"],
        "phone": p["phone"],
        "github": p["github"],
        "target_term": p["target_term"],
        "education": p["education"],
        "skills": p["skills"],
        "projects": p["projects"],
        "experience": p["experience"],
        "leadership": p["leadership"],
        "fit_notes": p["fit_notes"],
        "version": PROFILE_VERSION,
    }
