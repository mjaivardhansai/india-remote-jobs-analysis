# India Remote Jobs Analysis — Findings Report

> **⚠ Synthetic data.** All 2,400 postings analysed here were
> simulated by `generate_dataset.py` (fixed seed, placeholder companies).
> Every figure below describes that sample only. This is a portfolio
> analytics project, not labour-market research, and no number here should
> be quoted as a real market statistic.

## Executive summary

- **2,400** clean postings (2026-01-01 to
  2026-12-24), after removing 36 duplicate/invalid
  rows from 2,436 raw rows (see `DATA_QUALITY.md`).
- **65.3%** of postings are fully remote and
  **48.3%** are entry-level (0–1 years), but only
  **21.6%** are entry-level, remote *and* in a
  data role — the slice most relevant to a new data analyst.
- Median salary is **8.7 LPA** (IQR 6.6–11.7, p90
  15.55); the mean (9.71) sits above the median, i.e. pay is
  right-skewed by senior/specialist roles.
- Experience is the dominant salary driver: each extra year is associated
  with **+1.08 LPA** (OLS, R² = 0.52,
  r = 0.721).
- Remote share drifts down across 2026, from 80.2% in
  2026-01 to 56.9% in 2026-12
  (trend -1.31 pp/month), while posting
  volume grows (+5.9 postings/month).

## Methodology

1. **Generation** — seeded synthetic generator with role-specific salary
   bases/growth, city and company-type multipliers, lognormal pay noise,
   planted seasonality (volume up, remote share down) and documented dirt
   (duplicates, missing values, case variants, outliers).
2. **Cleaning/validation** — type/range checks, de-duplication on `job_id`,
   canonicalisation, deliberate NULL-salary policy; full audit in
   `DATA_QUALITY.md` (98.52% retention,
   97.75% salary coverage).
3. **Analysis** — percentiles (linear interpolation), Pearson correlation,
   hand-implemented OLS regression, linear trend + 3-month extrapolation,
   skill co-occurrence with lift; cross-checked with the advanced SQL in
   `../queries.sql` (CTEs, window functions, recursive skill explosion)
   against the generated SQLite database.
4. **Presentation** — this report, SVG charts, and a self-contained
   interactive `dashboard.html` (filters recompute KPIs/charts in-browser).

## Key findings

### 1. Pay by role (percentiles, LPA)

| Role | Postings | Share % | p25 | Median | p75 | p90 | Remote % | Avg applicants |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Data Analyst | 374 | 15.6 | 5.8 | 7.1 | 9.3 | 12.1 | 65.5 | 803 |
| Business Analyst | 256 | 10.7 | 6.6 | 8.3 | 10.45 | 13.98 | 68.0 | 823 |
| Full Stack Developer | 255 | 10.6 | 8.7 | 10.4 | 13.2 | 17.01 | 62.7 | 835 |
| Backend Developer | 248 | 10.3 | 7.7 | 9.3 | 12.35 | 14.89 | 66.9 | 841 |
| Junior Data Analyst | 244 | 10.2 | 4.5 | 5.6 | 7.0 | 9.31 | 64.8 | 790 |
| Frontend Developer | 236 | 9.8 | 6.95 | 8.35 | 11.6 | 15.88 | 65.7 | 771 |
| Data Engineer | 226 | 9.4 | 8.95 | 10.7 | 13.35 | 18.04 | 64.6 | 876 |
| Machine Learning Engineer | 206 | 8.6 | 10.3 | 12.8 | 16.55 | 21.18 | 62.6 | 846 |
| Data Quality Analyst | 180 | 7.5 | 5.1 | 6.2 | 8.0 | 10.08 | 62.8 | 820 |
| Product Analyst | 175 | 7.3 | 7.78 | 9.8 | 12.53 | 16.49 | 69.7 | 847 |

Machine Learning Engineer pays the highest median (12.8 LPA) and
Junior Data Analyst the lowest (5.6 LPA) — a
2.3× gap. Within-role spreads
(p90 − p25) are wide, so quoting only an average salary would mislead;
percentiles are the honest summary for skewed pay data.

![Median salary by role](charts/median_salary_by_role.svg)

### 2. Pay by experience band (LPA)

| Experience band | Postings | p25 | Median | p75 | p90 | Avg applicants |
|---|---:|---:|---:|---:|---:|---:|
| 0-1 years (Entry) | 1159 | 5.6 | 7.1 | 8.8 | 10.3 | 1104 |
| 2-3 years | 554 | 7.3 | 9.2 | 11.3 | 13.2 | 735 |
| 4-5 years | 326 | 8.8 | 11.1 | 13.5 | 15.98 | 413 |
| 6-8 years | 226 | 11.4 | 14.2 | 17.2 | 19.8 | 424 |
| 9+ years | 135 | 13.93 | 17.9 | 20.6 | 25.92 | 430 |

Median pay rises from 7.1 LPA at entry level to
17.9 LPA for 9+ years, while average
applicants per posting fall from 1104 to
430 — senior roles pay more *and* are less
contested in this sample.

![Median salary by experience band](charts/median_salary_by_experience.svg)

### 3. What drives salary? Correlation & regression

| Relationship | Pearson r |
|---|---:|
| Experience ↔ salary | 0.721 |
| Applicants ↔ salary | -0.297 |
| Experience ↔ applicants | -0.483 |

OLS regression `salary_lpa ~ experience_years` (n = 2,346):
**salary ≈ 6.92 + 1.08 × years**,
R² = 0.520, residual SD ≈ 3.02 LPA.
Experience alone explains about 52% of salary
variance; the rest is role, city, company type and noise — exactly the
structure planted in the generator, which the pipeline successfully recovers.

### 4. Remote-share and volume trend by month

| Month | Postings | Remote % | Median salary (LPA) | Avg applicants |
|---|---:|---:|---:|---:|
| 2026-01 | 162 | 80.2 | 8.6 | 903 |
| 2026-02 | 174 | 63.2 | 8.3 | 810 |
| 2026-03 | 172 | 68.0 | 8.6 | 852 |
| 2026-04 | 175 | 74.3 | 8.5 | 884 |
| 2026-05 | 206 | 68.4 | 8.8 | 826 |
| 2026-06 | 197 | 64.0 | 8.6 | 863 |
| 2026-07 | 201 | 60.2 | 9.1 | 825 |
| 2026-08 | 227 | 65.6 | 8.8 | 864 |
| 2026-09 | 222 | 64.9 | 8.9 | 833 |
| 2026-10 | 222 | 63.5 | 8.9 | 798 |
| 2026-11 | 245 | 60.0 | 9.25 | 696 |
| 2026-12 | 197 | 56.9 | 8.3 | 775 |

![Remote share by month](charts/remote_share_by_month.svg)
![Postings by month](charts/postings_by_month.svg)

Linear-trend extrapolation (illustrative only — synthetic data, no
seasonality model):

| Forecast month | Forecast postings | Forecast remote % |
|---|---:|---:|
| 2027-01 | 238 | 57.2 |
| 2027-02 | 244 | 55.9 |
| 2027-03 | 250 | 54.6 |

### 5. Skills: demand and co-occurrence

| Skill | Mentions | Share of postings % |
|---|---:|---:|
| SQL | 1433 | 59.7 |
| Python | 1050 | 43.8 |
| Excel | 644 | 26.8 |
| JavaScript | 392 | 16.3 |
| Communication | 351 | 14.6 |
| Power BI | 344 | 14.3 |
| Tableau | 337 | 14.0 |
| React | 282 | 11.8 |
| Statistics | 262 | 10.9 |
| REST APIs | 253 | 10.5 |

SQL appears in 59.7% of postings — it is
the closest thing to a universal requirement in the sample.

| Skill pair | Co-occurrences | Share % | Lift |
|---|---:|---:|---:|
| Python + SQL | 673 | 28.0 | 1.07 |
| Excel + SQL | 503 | 21.0 | 1.31 |
| Communication + SQL | 272 | 11.3 | 1.3 |
| Power BI + SQL | 267 | 11.1 | 1.3 |
| SQL + Tableau | 256 | 10.7 | 1.27 |
| Excel + Python | 255 | 10.6 | 0.91 |
| JavaScript + React | 211 | 8.8 | 4.58 |
| Data Cleaning + SQL | 187 | 7.8 | 1.28 |
| Excel + Power BI | 181 | 7.5 | 1.96 |
| Communication + Excel | 167 | 7.0 | 1.77 |

The most common pair is **Python + SQL** (673 postings,
lift 1.07). Lift > 1 means the pair occurs together more often
than independence would predict — useful for deciding which skills to learn
as a bundle rather than in isolation.

![Top skills](charts/top_skills.svg)

### 6. Entry-level funnel

| Stage | Postings | Share of all % |
|---|---:|---:|
| All postings | 2400 | 100.0 |
| Entry-level (0-1 yrs) | 1159 | 48.3 |
| Entry-level + Remote | 749 | 31.2 |
| Entry-level + Remote + Data role | 519 | 21.6 |

Each filter a new graduate applies (entry-level → remote → data role) shrinks
the pool sharply: the final slice is 519 of
2,400 postings. Broadening any one criterion (e.g.
accepting hybrid) expands options far more than adding another skill.

### 7. City comparison

| City | Postings | Median salary (LPA) | p75 | Remote % | Avg applicants |
|---|---:|---:|---:|---:|---:|
| Bengaluru | 575 | 9.1 | 11.8 | 56.9 | 783 |
| Remote - India | 392 | 8.9 | 11.8 | 100.0 | 945 |
| Hyderabad | 387 | 8.4 | 11.1 | 63.3 | 801 |
| Pune | 281 | 8.2 | 10.95 | 58.4 | 832 |
| Chennai | 269 | 8.5 | 11.6 | 57.2 | 748 |
| Delhi NCR | 251 | 8.7 | 11.8 | 57.8 | 794 |
| Mumbai | 245 | 8.7 | 12.5 | 57.6 | 861 |

Bengaluru shows the highest median (9.1
LPA) and Pune the lowest (8.2
LPA). Note "Remote - India" postings are location-agnostic; their median is
the cleanest benchmark for a remote-first job search.

## Limitations

- **Synthetic data**: relationships were planted by the generator, so
  "findings" validate the pipeline, not the real market. Do not cite them.
- Salary is a single simulated figure per posting (no CTC breakup, equity,
  or negotiation range); applicants are simulated counts, not observed.
- Regression is univariate and associational — no causal claims; role/city
  confounders are discussed but not jointly modelled.
- Forecast is a naive linear extrapolation of 12 points; it has no
  seasonality, uncertainty interval, or external validity.
- Skill extraction assumes clean semicolon lists; real postings need NLP.

## Recommendations (for a job-seeker using this framework on real data)

1. Lead with the universal skill (SQL) and bundle it with its
   highest-lift partner skill rather than learning tools in isolation.
2. Treat the entry-level + remote + data slice as scarce
   (21.6% here): apply early, and keep hybrid
   roles in scope to widen the funnel.
3. Benchmark offers against the p25–p75 band for the role/experience cell,
   not a single "average salary" headline.
4. Re-run this exact pipeline on a real, licensed postings dataset before
   acting on any number — the code is dataset-agnostic by design.
