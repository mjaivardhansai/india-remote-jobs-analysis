#!/usr/bin/env python3
"""Professional analytics pipeline for the synthetic India remote-jobs dataset.

SYNTHETIC DATA: every input row is simulated by ``generate_dataset.py``.
Findings describe that sample only — never real employers or market rates.

Pipeline (Python 3 standard library only, no installs):

    raw CSV ──► validate / clean ──► clean CSV + SQLite DB
                    │                      │
                    ▼                      ▼
            DATA_QUALITY.md        statistics (percentiles, correlation,
                                   OLS regression, trend forecast,
                                   skill co-occurrence with lift)
                                           │
                          ┌────────────────┼────────────────┐
                          ▼                ▼                ▼
                     REPORT.md      dashboard.html    charts/*.svg
                                    (interactive,
                                     self-contained)

Usage:
    python3 generate_dataset.py     # 1. (re)create the synthetic raw CSV
    python3 analysis.py             # 2. clean + analyse + render outputs
    python3 analysis.py --input data/remote_jobs_sample.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sqlite3
from collections import Counter, defaultdict
from datetime import date
from itertools import combinations
from pathlib import Path

from dashboard import build_dashboard

BASE = Path(__file__).parent
CSV_PATH = BASE / "data" / "remote_jobs_sample.csv"
CLEAN_CSV_PATH = BASE / "data" / "remote_jobs_clean.csv"
DB_PATH = BASE / "data" / "jobs.db"
REPORT_DIR = BASE / "report"
CHART_DIR = REPORT_DIR / "charts"

FIELDS = [
    "job_id", "role", "company_name", "company_type", "city", "work_mode",
    "experience_years", "experience_band", "skills", "salary_lpa",
    "posted_date", "applicants", "education", "industry",
]
BAND_ORDER = ["0-1 years (Entry)", "2-3 years", "4-5 years",
              "6-8 years", "9+ years"]
CITY_CANON = {c.lower(): c for c in
              ["Bengaluru", "Hyderabad", "Pune", "Chennai", "Mumbai",
               "Delhi NCR", "Remote - India"]}
MODE_CANON = {"remote": "Remote", "hybrid": "Hybrid", "on-site": "On-site",
              "onsite": "On-site", "on site": "On-site"}
SALARY_RANGE = (1.0, 100.0)       # plausible LPA window for this sample
EXPERIENCE_RANGE = (0, 40)
DATA_ROLES = {"Data Analyst", "Junior Data Analyst", "Data Quality Analyst",
              "Business Analyst", "Product Analyst", "Data Engineer",
              "Machine Learning Engineer"}


# --------------------------------------------------------------------------
# Statistics primitives (implemented manually; unit-tested in tests/)
# --------------------------------------------------------------------------
def percentile(values, p: float) -> float:
    """Linear-interpolation percentile, p in [0, 100] (numpy 'linear')."""
    xs = sorted(values)
    if not xs:
        raise ValueError("percentile of empty sequence")
    if not 0 <= p <= 100:
        raise ValueError("p must be in [0, 100]")
    if len(xs) == 1:
        return float(xs[0])
    rank = (p / 100) * (len(xs) - 1)
    lo, hi = math.floor(rank), math.ceil(rank)
    if lo == hi:
        return float(xs[int(rank)])
    return xs[lo] + (xs[hi] - xs[lo]) * (rank - lo)


def mean(values) -> float:
    xs = list(values)
    return sum(xs) / len(xs) if xs else float("nan")


def median(values) -> float:
    return percentile(values, 50)


def correlation(xs, ys) -> float:
    """Pearson correlation coefficient."""
    pairs = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    if len(pairs) < 3:
        return float("nan")
    mx, my = mean(p[0] for p in pairs), mean(p[1] for p in pairs)
    num = sum((x - mx) * (y - my) for x, y in pairs)
    den = math.sqrt(sum((x - mx) ** 2 for x, _ in pairs) *
                    sum((y - my) ** 2 for _, y in pairs))
    return num / den if den else float("nan")


def linear_regression(xs, ys) -> dict:
    """Ordinary least squares y ~ x with R², implemented from scratch."""
    pairs = [(float(x), float(y)) for x, y in zip(xs, ys)
             if x is not None and y is not None]
    n = len(pairs)
    if n < 3:
        raise ValueError("need at least 3 points for regression")
    mx, my = mean(p[0] for p in pairs), mean(p[1] for p in pairs)
    sxx = sum((x - mx) ** 2 for x, _ in pairs)
    if sxx == 0:
        raise ValueError("x has zero variance")
    slope = sum((x - mx) * (y - my) for x, y in pairs) / sxx
    intercept = my - slope * mx
    ss_tot = sum((y - my) ** 2 for _, y in pairs)
    ss_res = sum((y - (intercept + slope * x)) ** 2 for x, y in pairs)
    r2 = 1 - ss_res / ss_tot if ss_tot else float("nan")
    return {"slope": slope, "intercept": intercept, "r_squared": r2, "n": n,
            "residual_std": math.sqrt(ss_res / (n - 2)) if n > 2 else 0.0}


def skill_list(row: dict) -> list[str]:
    return [s.strip() for s in str(row.get("skills", "")).split(";") if s.strip()]


def skill_cooccurrence(rows, top: int = 12) -> list[dict]:
    """Top skill pairs with support count and lift (>1 = co-occur often)."""
    n = len(rows)
    singles, pairs = Counter(), Counter()
    for row in rows:
        skills = sorted(set(skill_list(row)))
        singles.update(skills)
        pairs.update(combinations(skills, 2))
    out = []
    for (a, b), count in pairs.most_common(top):
        lift = (count / n) / ((singles[a] / n) * (singles[b] / n)) if n else 0
        out.append({"skill_a": a, "skill_b": b, "pair": f"{a} + {b}",
                    "count": count, "share_pct": round(100 * count / n, 1),
                    "lift": round(lift, 2)})
    return out


def salary_profile(rows) -> dict:
    salaries = [r["salary_lpa"] for r in rows if r["salary_lpa"] is not None]
    if not salaries:
        return {"n": 0}
    return {"n": len(salaries), "mean": round(mean(salaries), 2),
            "p25": round(percentile(salaries, 25), 2),
            "median": round(median(salaries), 2),
            "p75": round(percentile(salaries, 75), 2),
            "p90": round(percentile(salaries, 90), 2),
            "min": min(salaries), "max": max(salaries)}


def group_by(rows, key) -> dict:
    groups: dict = defaultdict(list)
    for row in rows:
        groups[row[key]].append(row)
    return dict(groups)


# --------------------------------------------------------------------------
# Cleaning / validation
# --------------------------------------------------------------------------
def clean_rows(raw: list[dict]) -> tuple[list[dict], dict]:
    """Validate + clean raw CSV rows. Returns (clean rows, quality report).

    Deliberate missing-value policy (documented, not silent):
    * duplicate ``job_id``           -> keep first occurrence, drop the rest
    * missing / out-of-range salary  -> keep the posting, salary = None
      (excluded from salary statistics only; counted in the DQ report)
    * missing education              -> "Not specified"
    * city / work-mode case & space variants -> canonicalised
    * unparseable date, experience or applicants, or missing role
                                     -> row dropped (cannot be analysed)
    """
    checks = []

    def check(name, passed, failed, action):
        checks.append({"check": name, "passed": passed, "failed": failed,
                       "action": action})

    seen_ids, clean = set(), []
    stats = Counter()
    for raw_row in raw:
        row = {k: (v.strip() if isinstance(v, str) else v)
               for k, v in raw_row.items()}

        try:
            job_id = int(row["job_id"])
        except (TypeError, ValueError, KeyError):
            stats["dropped_bad_job_id"] += 1
            continue
        if job_id in seen_ids:
            stats["duplicates_removed"] += 1
            continue
        seen_ids.add(job_id)

        if not row.get("role"):
            stats["dropped_missing_role"] += 1
            continue
        try:
            posted = date.fromisoformat(str(row["posted_date"]))
            years = int(float(row["experience_years"]))
            applicants = int(float(row["applicants"]))
        except (TypeError, ValueError, KeyError):
            stats["dropped_unparseable"] += 1
            continue
        if not (EXPERIENCE_RANGE[0] <= years <= EXPERIENCE_RANGE[1]) \
                or applicants < 0:
            stats["dropped_out_of_range"] += 1
            continue

        city_raw = str(row.get("city", ""))
        city = CITY_CANON.get(city_raw.strip().lower(), city_raw.strip().title())
        if city != city_raw:
            stats["city_canonicalised"] += 1
        mode_raw = str(row.get("work_mode", ""))
        mode = MODE_CANON.get(mode_raw.strip().lower(), mode_raw.strip().title())
        if mode != mode_raw:
            stats["work_mode_canonicalised"] += 1

        salary_raw = row.get("salary_lpa")
        if salary_raw in ("", None):
            salary = None
            stats["salary_missing"] += 1
        else:
            try:
                salary = float(salary_raw)
            except ValueError:
                salary, stats["salary_unparseable"] = None, \
                    stats["salary_unparseable"] + 1
            if salary is not None and not (SALARY_RANGE[0] <= salary
                                           <= SALARY_RANGE[1]):
                salary = None
                stats["salary_out_of_range"] += 1

        education = row.get("education") or "Not specified"
        if education == "Not specified":
            stats["education_missing"] += 1

        from generate_dataset import experience_band
        band = experience_band(years)   # recompute; never trust the raw label
        if row.get("experience_band") and row["experience_band"] != band:
            stats["band_corrected"] += 1

        clean.append({
            "job_id": job_id, "role": row["role"],
            "company_name": row.get("company_name", ""),
            "company_type": row.get("company_type", ""),
            "city": city, "work_mode": mode,
            "experience_years": years, "experience_band": band,
            "skills": "; ".join(skill_list(row)),
            "salary_lpa": salary, "posted_date": posted.isoformat(),
            "applicants": applicants, "education": education,
            "industry": row.get("industry", ""),
        })

    clean.sort(key=lambda r: (r["posted_date"], r["job_id"]))
    n_raw, n_clean = len(raw), len(clean)
    check("job_id present & integer", n_raw - stats["dropped_bad_job_id"],
          stats["dropped_bad_job_id"], "drop row")
    check("job_id unique (no duplicates)",
          n_raw - stats["duplicates_removed"], stats["duplicates_removed"],
          "keep first occurrence")
    check("role present", n_raw - stats["dropped_missing_role"],
          stats["dropped_missing_role"], "drop row")
    check("posted_date / experience / applicants parseable & in range",
          n_clean, stats["dropped_unparseable"] + stats["dropped_out_of_range"],
          "drop row")
    check("salary present", n_clean - stats["salary_missing"],
          stats["salary_missing"], "keep row, salary = NULL")
    check(f"salary within {SALARY_RANGE[0]:.0f}-{SALARY_RANGE[1]:.0f} LPA",
          n_clean - stats["salary_out_of_range"] - stats["salary_unparseable"],
          stats["salary_out_of_range"] + stats["salary_unparseable"],
          "keep row, salary = NULL")
    check("education present", n_clean - stats["education_missing"],
          stats["education_missing"], "fill 'Not specified'")
    check("city canonical (case/whitespace)",
          n_clean - stats["city_canonicalised"], stats["city_canonicalised"],
          "canonicalise spelling")
    check("work_mode canonical (case/whitespace)",
          n_clean - stats["work_mode_canonicalised"],
          stats["work_mode_canonicalised"], "canonicalise spelling")
    check("experience_band matches experience_years",
          n_clean - stats["band_corrected"], stats["band_corrected"],
          "recompute band from years")

    quality = {"raw_rows": n_raw, "clean_rows": n_clean,
               "rows_dropped": n_raw - n_clean,
               "retention_pct": round(100 * n_clean / n_raw, 2) if n_raw else 0,
               "salary_coverage_pct": round(
                   100 * sum(r["salary_lpa"] is not None for r in clean)
                   / n_clean, 2) if n_clean else 0,
               "checks": checks, "counters": dict(stats)}
    return clean, quality


def load_raw(path: Path = CSV_PATH) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def write_clean_csv(rows, path: Path = CLEAN_CSV_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: ("" if row[k] is None else row[k])
                             for k in FIELDS})


def load_db(rows=None, db_path: str | Path = ":memory:") -> sqlite3.Connection:
    """Load clean rows into SQLite table ``jobs`` (used by queries.sql/tests)."""
    if rows is None:
        rows, _ = clean_rows(load_raw())
    conn = sqlite3.connect(db_path)
    conn.execute("DROP TABLE IF EXISTS jobs")
    conn.execute("""CREATE TABLE jobs (
        job_id INTEGER PRIMARY KEY, role TEXT, company_name TEXT,
        company_type TEXT, city TEXT, work_mode TEXT,
        experience_years INTEGER, experience_band TEXT, skills TEXT,
        salary_lpa REAL, posted_date TEXT, applicants INTEGER,
        education TEXT, industry TEXT)""")
    conn.executemany(
        f"INSERT INTO jobs VALUES ({','.join(':' + f for f in FIELDS)})", rows)
    conn.commit()
    return conn


# --------------------------------------------------------------------------
# Analysis
# --------------------------------------------------------------------------
def summarise(rows: list[dict]) -> dict:
    total = len(rows)
    by_role = group_by(rows, "role")
    by_band = group_by(rows, "experience_band")
    by_city = group_by(rows, "city")
    by_mode = group_by(rows, "work_mode")

    def profile(groups, order=None):
        keys = order or sorted(groups, key=lambda k: -len(groups[k]))
        return [{"group": k, "postings": len(groups[k]),
                 "share_pct": round(100 * len(groups[k]) / total, 1),
                 "remote_share_pct": round(
                     100 * mean(r["work_mode"] == "Remote"
                                for r in groups[k]), 1),
                 "avg_applicants": round(mean(r["applicants"]
                                              for r in groups[k])),
                 **salary_profile(groups[k])} for k in keys if k in groups]

    months = sorted({r["posted_date"][:7] for r in rows})
    monthly = []
    for i, month in enumerate(months):
        mrows = [r for r in rows if r["posted_date"][:7] == month]
        monthly.append({
            "month": month, "index": i + 1, "postings": len(mrows),
            "remote_share_pct": round(
                100 * mean(r["work_mode"] == "Remote" for r in mrows), 1),
            "median_salary": salary_profile(mrows).get("median"),
            "avg_applicants": round(mean(r["applicants"] for r in mrows)),
        })
    postings_trend = linear_regression([m["index"] for m in monthly],
                                       [m["postings"] for m in monthly])
    remote_trend = linear_regression([m["index"] for m in monthly],
                                     [m["remote_share_pct"] for m in monthly])
    forecast = [{"month_index": len(months) + k,
                 "label": f"2027-{k:02d}",
                 "forecast_postings": round(
                     postings_trend["intercept"]
                     + postings_trend["slope"] * (len(months) + k)),
                 "forecast_remote_share_pct": round(
                     remote_trend["intercept"]
                     + remote_trend["slope"] * (len(months) + k), 1)}
                for k in (1, 2, 3)]

    skills = Counter(s for r in rows for s in skill_list(r))
    entry = [r for r in rows if r["experience_years"] <= 1]
    funnel = [
        {"stage": "All postings", "count": total},
        {"stage": "Entry-level (0-1 yrs)", "count": len(entry)},
        {"stage": "Entry-level + Remote",
         "count": sum(r["work_mode"] == "Remote" for r in entry)},
        {"stage": "Entry-level + Remote + Data role",
         "count": sum(r["work_mode"] == "Remote" and r["role"] in DATA_ROLES
                      for r in entry)},
    ]
    for stage in funnel:
        stage["share_of_all_pct"] = round(100 * stage["count"] / total, 1)

    exp = [r["experience_years"] for r in rows]
    sal = [r["salary_lpa"] for r in rows]
    app = [r["applicants"] for r in rows]
    return {
        "synthetic": True,
        "total_postings": total,
        "date_range": [rows[0]["posted_date"], rows[-1]["posted_date"]],
        "overall_salary": salary_profile(rows),
        "remote_share_pct": round(
            100 * mean(r["work_mode"] == "Remote" for r in rows), 1),
        "entry_level_share_pct": round(100 * len(entry) / total, 1),
        "avg_applicants": round(mean(app)),
        "by_role": profile(by_role),
        "by_experience_band": profile(by_band, BAND_ORDER),
        "by_city": profile(by_city),
        "by_work_mode": profile(by_mode),
        "by_company_type": profile(group_by(rows, "company_type")),
        "by_industry": profile(group_by(rows, "industry")),
        "monthly": monthly,
        "monthly_postings_trend": {k: round(v, 3) if isinstance(v, float)
                                   else v for k, v in postings_trend.items()},
        "remote_share_trend": {k: round(v, 3) if isinstance(v, float)
                               else v for k, v in remote_trend.items()},
        "forecast_next_3_months": forecast,
        "top_skills": [{"skill": s, "mentions": c,
                        "share_pct": round(100 * c / total, 1)}
                       for s, c in skills.most_common(15)],
        "skill_cooccurrence": skill_cooccurrence(rows),
        "entry_level_funnel": funnel,
        "correlations": {
            "experience_vs_salary": round(correlation(exp, sal), 3),
            "applicants_vs_salary": round(correlation(app, sal), 3),
            "experience_vs_applicants": round(correlation(exp, app), 3),
        },
        "regression_salary_on_experience": {
            k: round(v, 4) if isinstance(v, float) else v
            for k, v in linear_regression(exp, sal).items()},
    }


# --------------------------------------------------------------------------
# SVG charts (pure Python, no dependencies)
# --------------------------------------------------------------------------
def _esc(text) -> str:
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;"))


def bar_chart_svg(title, labels, values, unit="") -> str:
    width, row_h, label_w = 820, 32, 250
    height = 64 + row_h * len(labels)
    max_v = max(values) if values else 1
    bars = []
    for i, (label, value) in enumerate(zip(labels, values)):
        y = 48 + i * row_h
        bar_w = (width - label_w - 110) * (value / max_v)
        bars.append(
            f'<text x="{label_w - 10}" y="{y + 16}" text-anchor="end" '
            f'font-size="13">{_esc(label)}</text>'
            f'<rect x="{label_w}" y="{y}" width="{bar_w:.0f}" height="20" '
            f'rx="4" fill="#2563eb"/>'
            f'<text x="{label_w + bar_w + 8:.0f}" y="{y + 16}" '
            f'font-size="13">{value}{unit}</text>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
            f'height="{height}" font-family="Arial, sans-serif">'
            f'<rect width="100%" height="100%" fill="white"/>'
            f'<text x="20" y="30" font-size="17" font-weight="bold">'
            f'{_esc(title)}</text>' + "".join(bars) + "</svg>")


def line_chart_svg(title, labels, values, trend_values=None, unit="") -> str:
    width, height = 820, 380
    left, right, top, bottom = 64, 24, 52, 48
    lo, hi = min(values), max(values)
    pad = (hi - lo) * 0.15 or 1
    lo, hi = lo - pad, hi + pad

    def xy(i, v):
        x = left + (width - left - right) * i / max(1, len(values) - 1)
        y = top + (height - top - bottom) * (1 - (v - lo) / (hi - lo))
        return x, y

    points = " ".join(f"{xy(i, v)[0]:.1f},{xy(i, v)[1]:.1f}"
                      for i, v in enumerate(values))
    dots = "".join(f'<circle cx="{xy(i, v)[0]:.1f}" cy="{xy(i, v)[1]:.1f}" '
                   f'r="3.5" fill="#2563eb"/>' for i, v in enumerate(values))
    xlabels = "".join(
        f'<text x="{xy(i, values[i])[0]:.0f}" y="{height - 22}" '
        f'text-anchor="middle" font-size="11">{_esc(labels[i][2:])}</text>'
        for i in range(len(labels)))
    trend = ""
    if trend_values:
        tp = " ".join(f"{xy(i, v)[0]:.1f},{xy(i, v)[1]:.1f}"
                      for i, v in enumerate(trend_values))
        trend = (f'<polyline points="{tp}" fill="none" stroke="#dc2626" '
                 f'stroke-width="2" stroke-dasharray="6 4"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
            f'height="{height}" font-family="Arial, sans-serif">'
            f'<rect width="100%" height="100%" fill="white"/>'
            f'<text x="20" y="30" font-size="17" font-weight="bold">'
            f'{_esc(title)}</text>'
            f'<text x="{left - 8}" y="{top + 4}" text-anchor="end" '
            f'font-size="11">{hi:.0f}{unit}</text>'
            f'<text x="{left - 8}" y="{height - bottom}" text-anchor="end" '
            f'font-size="11">{lo:.0f}{unit}</text>'
            f'<polyline points="{points}" fill="none" stroke="#2563eb" '
            f'stroke-width="2.5"/>{trend}{dots}{xlabels}</svg>')


# --------------------------------------------------------------------------
# Report rendering
# --------------------------------------------------------------------------
def _table(headers, rows) -> str:
    head = "| " + " | ".join(headers) + " |"
    sep = "|" + "|".join("---:" if i else "---" for i in range(len(headers))) + "|"
    body = "\n".join("| " + " | ".join(str(c) for c in row) + " |"
                     for row in rows)
    return f"{head}\n{sep}\n{body}"


def render_quality_md(q: dict) -> str:
    rows = [(c["check"], c["passed"], c["failed"], c["action"])
            for c in q["checks"]]
    return f"""# Data Quality Report — Synthetic India Remote Jobs Dataset

> **Synthetic data.** The raw CSV is generated by `generate_dataset.py`
> (seeded, reproducible) with a small amount of *deliberate, documented*
> dirt so this cleaning stage can be audited. No real postings are involved.

| Metric | Value |
|---|---:|
| Raw rows | {q['raw_rows']:,} |
| Clean rows analysed | {q['clean_rows']:,} |
| Rows dropped | {q['rows_dropped']:,} |
| Retention | {q['retention_pct']}% |
| Salary coverage after cleaning | {q['salary_coverage_pct']}% |

## Validation checks

{_table(["Check", "Passed", "Failed", "Action on failure"], rows)}

## Missing-value policy

- **Duplicates** (same `job_id`): keep first occurrence.
- **Missing / implausible salary**: keep the posting; salary set to NULL and
  excluded from salary statistics only (never imputed — imputation would
  fabricate the very distribution being studied).
- **Missing education**: filled with `Not specified` (categorical, low risk).
- **Case/whitespace variants** in city and work mode: canonicalised.
- **Unparseable dates / out-of-range experience or applicants**: row dropped.
- **Experience band**: always recomputed from `experience_years`, never
  trusted from the raw file.
"""


def render_report_md(s: dict, q: dict) -> str:
    o, reg, corr = s["overall_salary"], s["regression_salary_on_experience"], \
        s["correlations"]
    role_sorted = sorted(s["by_role"], key=lambda r: -r["median"])
    top_role, low_role = role_sorted[0], role_sorted[-1]
    entry_band, senior_band = s["by_experience_band"][0], s["by_experience_band"][-1]
    m = s["monthly"]
    city_sorted = sorted(s["by_city"], key=lambda r: -r["median"])
    top_skill, top_pair = s["top_skills"][0], s["skill_cooccurrence"][0]
    funnel = s["entry_level_funnel"]

    role_rows = [(r["group"], r["postings"], r["share_pct"], r["p25"],
                  r["median"], r["p75"], r["p90"], r["remote_share_pct"],
                  r["avg_applicants"]) for r in s["by_role"]]
    band_rows = [(r["group"], r["postings"], r["p25"], r["median"], r["p75"],
                  r["p90"], r["avg_applicants"])
                 for r in s["by_experience_band"]]
    city_rows = [(r["group"], r["postings"], r["median"], r["p75"],
                  r["remote_share_pct"], r["avg_applicants"])
                 for r in s["by_city"]]
    month_rows = [(r["month"], r["postings"], r["remote_share_pct"],
                   r["median_salary"], r["avg_applicants"]) for r in m]
    skill_rows = [(r["skill"], r["mentions"], r["share_pct"])
                  for r in s["top_skills"][:10]]
    pair_rows = [(r["pair"], r["count"], r["share_pct"], r["lift"])
                 for r in s["skill_cooccurrence"][:10]]
    funnel_rows = [(r["stage"], r["count"], r["share_of_all_pct"])
                   for r in funnel]
    forecast_rows = [(r["label"], r["forecast_postings"],
                      r["forecast_remote_share_pct"])
                     for r in s["forecast_next_3_months"]]

    return f"""# India Remote Jobs Analysis — Findings Report

> **⚠ Synthetic data.** All {s['total_postings']:,} postings analysed here were
> simulated by `generate_dataset.py` (fixed seed, placeholder companies).
> Every figure below describes that sample only. This is a portfolio
> analytics project, not labour-market research, and no number here should
> be quoted as a real market statistic.

## Executive summary

- **{s['total_postings']:,}** clean postings ({s['date_range'][0]} to
  {s['date_range'][1]}), after removing {q['rows_dropped']} duplicate/invalid
  rows from {q['raw_rows']:,} raw rows (see `DATA_QUALITY.md`).
- **{s['remote_share_pct']}%** of postings are fully remote and
  **{s['entry_level_share_pct']}%** are entry-level (0–1 years), but only
  **{funnel[-1]['share_of_all_pct']}%** are entry-level, remote *and* in a
  data role — the slice most relevant to a new data analyst.
- Median salary is **{o['median']} LPA** (IQR {o['p25']}–{o['p75']}, p90
  {o['p90']}); the mean ({o['mean']}) sits above the median, i.e. pay is
  right-skewed by senior/specialist roles.
- Experience is the dominant salary driver: each extra year is associated
  with **+{reg['slope']:.2f} LPA** (OLS, R² = {reg['r_squared']:.2f},
  r = {corr['experience_vs_salary']}).
- Remote share drifts down across 2026, from {m[0]['remote_share_pct']}% in
  {m[0]['month']} to {m[-1]['remote_share_pct']}% in {m[-1]['month']}
  (trend {s['remote_share_trend']['slope']:+.2f} pp/month), while posting
  volume grows ({s['monthly_postings_trend']['slope']:+.1f} postings/month).

## Methodology

1. **Generation** — seeded synthetic generator with role-specific salary
   bases/growth, city and company-type multipliers, lognormal pay noise,
   planted seasonality (volume up, remote share down) and documented dirt
   (duplicates, missing values, case variants, outliers).
2. **Cleaning/validation** — type/range checks, de-duplication on `job_id`,
   canonicalisation, deliberate NULL-salary policy; full audit in
   `DATA_QUALITY.md` ({q['retention_pct']}% retention,
   {q['salary_coverage_pct']}% salary coverage).
3. **Analysis** — percentiles (linear interpolation), Pearson correlation,
   hand-implemented OLS regression, linear trend + 3-month extrapolation,
   skill co-occurrence with lift; cross-checked with the advanced SQL in
   `../queries.sql` (CTEs, window functions, recursive skill explosion)
   against the generated SQLite database.
4. **Presentation** — this report, SVG charts, and a self-contained
   interactive `dashboard.html` (filters recompute KPIs/charts in-browser).

## Key findings

### 1. Pay by role (percentiles, LPA)

{_table(["Role", "Postings", "Share %", "p25", "Median", "p75", "p90", "Remote %", "Avg applicants"], role_rows)}

{top_role['group']} pays the highest median ({top_role['median']} LPA) and
{low_role['group']} the lowest ({low_role['median']} LPA) — a
{top_role['median'] / low_role['median']:.1f}× gap. Within-role spreads
(p90 − p25) are wide, so quoting only an average salary would mislead;
percentiles are the honest summary for skewed pay data.

![Median salary by role](charts/median_salary_by_role.svg)

### 2. Pay by experience band (LPA)

{_table(["Experience band", "Postings", "p25", "Median", "p75", "p90", "Avg applicants"], band_rows)}

Median pay rises from {entry_band['median']} LPA at entry level to
{senior_band['median']} LPA for {senior_band['group']}, while average
applicants per posting fall from {entry_band['avg_applicants']} to
{senior_band['avg_applicants']} — senior roles pay more *and* are less
contested in this sample.

![Median salary by experience band](charts/median_salary_by_experience.svg)

### 3. What drives salary? Correlation & regression

| Relationship | Pearson r |
|---|---:|
| Experience ↔ salary | {corr['experience_vs_salary']} |
| Applicants ↔ salary | {corr['applicants_vs_salary']} |
| Experience ↔ applicants | {corr['experience_vs_applicants']} |

OLS regression `salary_lpa ~ experience_years` (n = {reg['n']:,}):
**salary ≈ {reg['intercept']:.2f} + {reg['slope']:.2f} × years**,
R² = {reg['r_squared']:.3f}, residual SD ≈ {reg['residual_std']:.2f} LPA.
Experience alone explains about {reg['r_squared'] * 100:.0f}% of salary
variance; the rest is role, city, company type and noise — exactly the
structure planted in the generator, which the pipeline successfully recovers.

### 4. Remote-share and volume trend by month

{_table(["Month", "Postings", "Remote %", "Median salary (LPA)", "Avg applicants"], month_rows)}

![Remote share by month](charts/remote_share_by_month.svg)
![Postings by month](charts/postings_by_month.svg)

Linear-trend extrapolation (illustrative only — synthetic data, no
seasonality model):

{_table(["Forecast month", "Forecast postings", "Forecast remote %"], forecast_rows)}

### 5. Skills: demand and co-occurrence

{_table(["Skill", "Mentions", "Share of postings %"], skill_rows)}

{top_skill['skill']} appears in {top_skill['share_pct']}% of postings — it is
the closest thing to a universal requirement in the sample.

{_table(["Skill pair", "Co-occurrences", "Share %", "Lift"], pair_rows)}

The most common pair is **{top_pair['pair']}** ({top_pair['count']} postings,
lift {top_pair['lift']}). Lift > 1 means the pair occurs together more often
than independence would predict — useful for deciding which skills to learn
as a bundle rather than in isolation.

![Top skills](charts/top_skills.svg)

### 6. Entry-level funnel

{_table(["Stage", "Postings", "Share of all %"], funnel_rows)}

Each filter a new graduate applies (entry-level → remote → data role) shrinks
the pool sharply: the final slice is {funnel[-1]['count']} of
{s['total_postings']:,} postings. Broadening any one criterion (e.g.
accepting hybrid) expands options far more than adding another skill.

### 7. City comparison

{_table(["City", "Postings", "Median salary (LPA)", "p75", "Remote %", "Avg applicants"], city_rows)}

{city_sorted[0]['group']} shows the highest median ({city_sorted[0]['median']}
LPA) and {city_sorted[-1]['group']} the lowest ({city_sorted[-1]['median']}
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

1. Lead with the universal skill ({top_skill['skill']}) and bundle it with its
   highest-lift partner skill rather than learning tools in isolation.
2. Treat the entry-level + remote + data slice as scarce
   ({funnel[-1]['share_of_all_pct']}% here): apply early, and keep hybrid
   roles in scope to widen the funnel.
3. Benchmark offers against the p25–p75 band for the role/experience cell,
   not a single "average salary" headline.
4. Re-run this exact pipeline on a real, licensed postings dataset before
   acting on any number — the code is dataset-agnostic by design.
"""


def main() -> None:
    ap = argparse.ArgumentParser(description="Clean + analyse synthetic jobs data")
    ap.add_argument("--input", default=str(CSV_PATH))
    ap.add_argument("--report-dir", default=str(REPORT_DIR))
    args = ap.parse_args()
    report_dir = Path(args.report_dir)
    chart_dir = report_dir / "charts"
    chart_dir.mkdir(parents=True, exist_ok=True)

    raw = load_raw(Path(args.input))
    rows, quality = clean_rows(raw)
    summary = summarise(rows)

    write_clean_csv(rows)
    conn = load_db(rows, DB_PATH)
    conn.close()
    (report_dir / "summary.json").write_text(
        json.dumps({"quality": quality, "summary": summary}, indent=2),
        encoding="utf-8")
    (report_dir / "DATA_QUALITY.md").write_text(
        render_quality_md(quality), encoding="utf-8")
    (report_dir / "REPORT.md").write_text(
        render_report_md(summary, quality), encoding="utf-8")
    (report_dir / "dashboard.html").write_text(
        build_dashboard(rows, summary), encoding="utf-8")

    by_median = sorted(summary["by_role"], key=lambda r: -r["median"])
    charts = {
        "median_salary_by_role.svg": bar_chart_svg(
            "Median salary by role (LPA, synthetic data)",
            [r["group"] for r in by_median], [r["median"] for r in by_median],
            " LPA"),
        "postings_by_role.svg": bar_chart_svg(
            "Postings by role (synthetic data)",
            [r["group"] for r in summary["by_role"]],
            [r["postings"] for r in summary["by_role"]]),
        "median_salary_by_experience.svg": bar_chart_svg(
            "Median salary by experience band (LPA, synthetic data)",
            [r["group"] for r in summary["by_experience_band"]],
            [r["median"] for r in summary["by_experience_band"]], " LPA"),
        "top_skills.svg": bar_chart_svg(
            "Most requested skills (synthetic data)",
            [r["skill"] for r in summary["top_skills"][:10]],
            [r["mentions"] for r in summary["top_skills"][:10]]),
    }
    m = summary["monthly"]
    rt, pt = summary["remote_share_trend"], summary["monthly_postings_trend"]
    charts["remote_share_by_month.svg"] = line_chart_svg(
        "Remote share by month % (synthetic data, dashed = trend)",
        [r["month"] for r in m], [r["remote_share_pct"] for r in m],
        [round(rt["intercept"] + rt["slope"] * r["index"], 1) for r in m], "%")
    charts["postings_by_month.svg"] = line_chart_svg(
        "Postings by month (synthetic data, dashed = trend)",
        [r["month"] for r in m], [r["postings"] for r in m],
        [round(pt["intercept"] + pt["slope"] * r["index"]) for r in m])
    for name, svg in charts.items():
        (chart_dir / name).write_text(svg, encoding="utf-8")

    print(f"Raw {quality['raw_rows']:,} -> clean {quality['clean_rows']:,} rows "
          f"({quality['retention_pct']}% retained, "
          f"salary coverage {quality['salary_coverage_pct']}%)")
    print(f"Median salary {summary['overall_salary']['median']} LPA | "
          f"remote {summary['remote_share_pct']}% | "
          f"entry-level {summary['entry_level_share_pct']}%")
    print(f"Wrote {report_dir}/REPORT.md, DATA_QUALITY.md, dashboard.html, "
          f"summary.json, charts/*.svg")
    print(f"Wrote {CLEAN_CSV_PATH} and {DB_PATH}")


if __name__ == "__main__":
    main()
