# Data Dictionary — Synthetic India Remote Jobs Dataset

> **Synthetic/sample data.** Every value is simulated by
> `generate_dataset.py` (seed `20261218`). Company names are placeholders
> (`Sample Company NN`). Nothing describes real employers, vacancies, or
> market rates. Salary is in **LPA** (lakhs per annum, ₹100,000/year).

Files: raw `data/remote_jobs_sample.csv` (2,436 rows incl. deliberate
duplicates/defects) → cleaned `data/remote_jobs_clean.csv` and SQLite table
`jobs` in `data/jobs.db` (2,400 rows). Cleaning rules and counts:
`report/DATA_QUALITY.md`.

| Column | Type | Example | Description / allowed values | Cleaning rule |
|---|---|---|---|---|
| `job_id` | int | `709` | Unique posting identifier | Duplicates dropped (keep first); non-integer dropped |
| `role` | text | `Data Analyst` | One of 10 roles: Data Analyst, Junior Data Analyst, Data Quality Analyst, Business Analyst, Product Analyst, Data Engineer, Machine Learning Engineer, Frontend Developer, Backend Developer, Full Stack Developer | Missing → row dropped |
| `company_name` | text | `Sample Company 03` | Placeholder employer (`Sample Company 01`–`80`) | As-is |
| `company_type` | text | `Startup` | `Startup`, `Mid-size`, `Enterprise`, `Agency` | As-is |
| `city` | text | `Bengaluru` | `Bengaluru`, `Hyderabad`, `Pune`, `Chennai`, `Mumbai`, `Delhi NCR`, or `Remote - India` (location-agnostic) | Case/whitespace variants canonicalised |
| `work_mode` | text | `Remote` | `Remote`, `Hybrid`, `On-site` | Case variants canonicalised |
| `experience_years` | int | `3` | Minimum years of experience sought, 0–12 in this sample | Unparseable or outside 0–40 → row dropped |
| `experience_band` | text | `2-3 years` | Derived band: `0-1 years (Entry)`, `2-3 years`, `4-5 years`, `6-8 years`, `9+ years` | Always recomputed from `experience_years` |
| `skills` | text | `SQL; Python; Power BI` | Semicolon-separated skill list (2+ skills; 20+ distinct skills overall) | Trimmed, re-joined with `; ` |
| `salary_lpa` | float, nullable | `8.7` | Simulated annual salary in lakhs per annum | Missing, unparseable, or outside 1–100 LPA → `NULL` (row kept, excluded from salary stats; never imputed) |
| `posted_date` | date (ISO) | `2026-03-15` | Posting date, spread across Jan–Dec 2026 | Unparseable → row dropped |
| `applicants` | int | `642` | Simulated number of applicants | Negative/unparseable → row dropped |
| `education` | text | `Bachelor's` | `Bachelor's`, `Master's`, `Diploma`, `PhD`, `Any Graduate` | Missing → `Not specified` |
| `industry` | text | `Fintech` | `IT Services`, `Fintech`, `E-commerce`, `Healthcare`, `EdTech`, `SaaS`, `Logistics`, `Media` | As-is |

## Generation model (so "findings" can be interpreted honestly)

- Role determines base salary, per-year growth, and the skill pool;
  city, company type and work mode apply multipliers; pay noise is lognormal.
- Posting volume rises through 2026 and remote probability drifts down
  (planted trend signals the analysis is expected to recover).
- Applicants are higher for entry-level and remote postings.
- Deliberate defects: ~1.5% duplicate rows, ~2% missing salary, ~3% missing
  education, a few case/whitespace variants, 6 out-of-range salaries.
