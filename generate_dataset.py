#!/usr/bin/env python3
"""Generate a rich, reproducible *synthetic* India tech-jobs dataset.

SYNTHETIC DATA NOTICE
---------------------
Every row is invented by this script (fixed seed). Company names are
placeholders ("Sample Company NN"), salaries/applicants are simulated, and
nothing here describes real employers or the real labour market. The point is
to demonstrate a professional analytics pipeline end to end.

The raw file intentionally contains a small, documented amount of "dirt" so
the cleaning stage in ``analysis.py`` has real work to do and can be audited:

* ~1.5% exact duplicate rows (same ``job_id`` re-posted),
* ~2% missing ``salary_lpa`` and ~3% missing ``education``,
* a few whitespace / capitalisation variants in ``city`` / ``work_mode``,
* a handful of out-of-range salaries (data-entry errors).

Usage:
    python3 generate_dataset.py [--rows 2400] [--seed 20261218]
                                [--out data/remote_jobs_sample.csv]
"""
from __future__ import annotations

import argparse
import csv
import random
from datetime import date, timedelta
from pathlib import Path

DEFAULT_SEED = 20261218
DEFAULT_ROWS = 2400

FIELDS = [
    "job_id", "role", "company_name", "company_type", "city", "work_mode",
    "experience_years", "experience_band", "skills", "salary_lpa",
    "posted_date", "applicants", "education", "industry",
]

# role -> (weight, base salary LPA at 0 yrs, salary growth per year, skill pool)
ROLES = {
    "Data Analyst": (16, 5.2, 0.85,
                     ["SQL", "Python", "Excel", "Power BI", "Tableau",
                      "Statistics", "Data Cleaning", "Communication"]),
    "Junior Data Analyst": (10, 4.0, 0.65,
                            ["SQL", "Excel", "Python", "Tableau", "Power BI",
                             "Data Cleaning", "Communication"]),
    "Data Quality Analyst": (8, 4.6, 0.70,
                             ["SQL", "Data Cleaning", "Excel", "Python",
                              "Data Validation", "ETL", "Communication"]),
    "Business Analyst": (11, 6.0, 0.95,
                         ["SQL", "Excel", "Communication", "Power BI",
                          "Requirements Gathering", "Python", "Tableau"]),
    "Product Analyst": (7, 7.0, 1.10,
                        ["SQL", "Python", "Statistics", "A/B Testing", "Excel",
                         "Tableau", "Communication"]),
    "Data Engineer": (10, 8.0, 1.25,
                      ["Python", "SQL", "ETL", "Spark", "Airflow", "AWS",
                       "Data Modelling"]),
    "Machine Learning Engineer": (8, 9.5, 1.45,
                                  ["Python", "Machine Learning", "SQL",
                                   "Statistics", "Deep Learning", "AWS",
                                   "Docker"]),
    "Frontend Developer": (10, 6.2, 1.00,
                           ["JavaScript", "React", "HTML", "CSS", "TypeScript",
                            "REST APIs", "Git"]),
    "Backend Developer": (10, 7.2, 1.15,
                          ["Java", "Python", "SQL", "REST APIs", "Node.js",
                           "Docker", "AWS", "Git"]),
    "Full Stack Developer": (10, 7.8, 1.20,
                             ["JavaScript", "React", "Node.js", "SQL",
                              "REST APIs", "HTML", "CSS", "Git", "Docker"]),
}

COMPANY_TYPES = [("Startup", 0.34, 0.96), ("Mid-size", 0.33, 1.00),
                 ("Enterprise", 0.22, 1.10), ("Agency", 0.11, 0.90)]
# city -> (weight, salary multiplier). "Remote - India" = location-agnostic.
CITIES = [("Bengaluru", 0.24, 1.10), ("Hyderabad", 0.16, 1.04),
          ("Pune", 0.13, 1.02), ("Chennai", 0.11, 0.98),
          ("Mumbai", 0.10, 1.08), ("Delhi NCR", 0.10, 1.05),
          ("Remote - India", 0.16, 1.00)]
INDUSTRIES = ["IT Services", "Fintech", "E-commerce", "Healthcare",
              "EdTech", "SaaS", "Logistics", "Media"]
EDUCATION = [("Bachelor's", 0.62), ("Master's", 0.24),
             ("Diploma", 0.06), ("PhD", 0.03), ("Any Graduate", 0.05)]


def experience_band(years: int) -> str:
    if years <= 1:
        return "0-1 years (Entry)"
    if years <= 3:
        return "2-3 years"
    if years <= 5:
        return "4-5 years"
    if years <= 8:
        return "6-8 years"
    return "9+ years"


def _weighted(rng: random.Random, pairs):
    return rng.choices([p[0] for p in pairs], weights=[p[1] for p in pairs])[0]


def _pick_skills(rng: random.Random, pool: list[str], years: int) -> list[str]:
    """Core skills are near-universal; breadth grows with seniority."""
    chosen = []
    for i, skill in enumerate(pool):
        p = 0.92 if i == 0 else max(0.28, 0.78 - 0.09 * i)
        if rng.random() < p:
            chosen.append(skill)
    target = min(len(pool), 2 + (years >= 2) + (years >= 5) + rng.choice([0, 1, 1, 2]))
    rng.shuffle(chosen)
    chosen = chosen[:max(2, target)] if len(chosen) >= 2 else pool[:2]
    return [s for s in pool if s in chosen]  # stable, readable pool order


def generate(rows: int = DEFAULT_ROWS, seed: int = DEFAULT_SEED) -> list[dict]:
    rng = random.Random(seed)
    role_names = list(ROLES)
    role_weights = [ROLES[r][0] for r in role_names]
    start = date(2026, 1, 1)
    records: list[dict] = []

    for job_id in range(1, rows + 1):
        # Posting volume grows through 2026 and the remote share drifts down
        # (return-to-office) — planted signals the analysis should recover.
        month = rng.choices(range(1, 13),
                            weights=[1 + 0.045 * m for m in range(12)])[0]
        posted = start + timedelta(days=(month - 1) * 30 + rng.randrange(0, 28))
        if posted.year != 2026:
            posted = date(2026, 12, rng.randrange(1, 29))

        role = rng.choices(role_names, weights=role_weights)[0]
        _, base, growth, pool = ROLES[role]
        years = min(12, int(rng.expovariate(1 / 3.1)))  # entry-heavy, long tail
        company_type = _weighted(rng, [(c[0], c[1]) for c in COMPANY_TYPES])
        type_mult = next(c[2] for c in COMPANY_TYPES if c[0] == company_type)
        city = _weighted(rng, [(c[0], c[1]) for c in CITIES])
        city_mult = next(c[2] for c in CITIES if c[0] == city)

        remote_p = 0.64 - 0.014 * (month - 1)          # 64% Jan -> ~49% Dec
        if city == "Remote - India":
            work_mode = "Remote"
        else:
            work_mode = rng.choices(
                ["Remote", "Hybrid", "On-site"],
                weights=[remote_p, 0.24, max(0.05, 0.76 - remote_p)])[0]

        mode_mult = {"Remote": 1.03, "Hybrid": 1.00, "On-site": 0.98}[work_mode]
        salary = (base + growth * years) * city_mult * type_mult * mode_mult
        salary *= rng.lognormvariate(0, 0.16)
        salary = round(max(2.4, salary), 1)

        # Applicants: entry-level + remote attract far more; pay attracts some.
        lam = 520 * (1.55 if years <= 1 else 1.0 if years <= 3 else 0.55)
        lam *= 1.45 if work_mode == "Remote" else 1.0 if work_mode == "Hybrid" else 0.7
        lam *= 1 + 0.012 * salary
        applicants = max(5, int(rng.gauss(lam, lam * 0.42)))

        records.append({
            "job_id": job_id,
            "role": role,
            "company_name": f"Sample Company {rng.randrange(1, 81):02d}",
            "company_type": company_type,
            "city": city,
            "work_mode": work_mode,
            "experience_years": years,
            "experience_band": experience_band(years),
            "skills": "; ".join(_pick_skills(rng, pool, years)),
            "salary_lpa": salary,
            "posted_date": posted.isoformat(),
            "applicants": applicants,
            "education": _weighted(rng, EDUCATION),
            "industry": rng.choice(INDUSTRIES),
        })

    _inject_dirt(rng, records)
    records.sort(key=lambda r: (str(r["posted_date"]), int(r["job_id"])))
    return records


def _inject_dirt(rng: random.Random, records: list[dict]) -> None:
    """Documented, deliberate defects for the cleaning stage to catch."""
    n = len(records)
    for rec in rng.sample(records, int(n * 0.02)):      # missing salary
        rec["salary_lpa"] = ""
    for rec in rng.sample(records, int(n * 0.03)):      # missing education
        rec["education"] = ""
    for rec in rng.sample(records, 12):                 # case/space variants
        rec["city"] = f"  {str(rec['city']).lower()} "
    for rec in rng.sample(records, 8):                  # case variants
        rec["work_mode"] = str(rec["work_mode"]).upper()
    for rec in rng.sample(records, 6):                  # out-of-range salary
        rec["salary_lpa"] = rng.choice([-5.0, 0, 999.0])
    for rec in rng.sample(records, int(n * 0.015)):     # exact duplicates
        records.append(dict(rec))


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate synthetic jobs dataset")
    ap.add_argument("--rows", type=int, default=DEFAULT_ROWS)
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    ap.add_argument("--out", default="data/remote_jobs_sample.csv")
    args = ap.parse_args()
    records = generate(args.rows, args.seed)
    out = Path(args.out)
    if not out.is_absolute():
        out = Path(__file__).parent / out
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(records)
    print(f"Wrote {len(records)} synthetic rows (seed={args.seed}) to {out}")


if __name__ == "__main__":
    main()
