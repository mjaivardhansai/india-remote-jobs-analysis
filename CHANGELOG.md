# Changelog

All notable changes to this project are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/);
versioning follows [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed
- README now shows a live GitHub Actions CI status badge (instead of a
  static one) and embeds a chart-preview section with four of the
  generated SVG charts, so visitors see the analysis output without
  opening the report or dashboard first.

## [2.0.0] — 2026-12-18

Professional-grade upgrade of the original portfolio project.
Data remains **synthetic/sample** throughout.

### Added
- Richer seeded dataset: 2,400 clean postings (2,436 raw) across 10 roles,
  7 cities, 8 industries, 4 company types, Jan–Dec 2026, with
  `DATA_DICTIONARY.md` documenting schema and the generation model.
- Data-cleaning/validation pipeline with an auditable
  `report/DATA_QUALITY.md` (10 checks, passed/failed counts, deliberate
  missing-value policy) plus clean CSV and SQLite outputs.
- Advanced analysis: salary percentiles (p25/median/p75/p90) by role and
  experience band, skill demand and co-occurrence pairs with lift,
  remote-share monthly trend, entry-level funnel, city comparison,
  Pearson correlations, hand-implemented OLS regression (salary ~
  experience, with R²), and a linear trend forecast.
- Interactive self-contained `report/dashboard.html` (inline CSS/JS,
  embedded JSON, SVG charts, role/work-mode/experience filters that
  recompute KPIs and charts; no CDN, works offline).
- `queries.sql` rewritten with 12 advanced SQLite queries: CTEs, recursive
  skill explosion, window functions (ROW_NUMBER/RANK/DENSE_RANK/LAG,
  running totals), nearest-rank percentiles, co-occurrence with lift.
- Expanded test suite: 45 tests across statistics, cleaning, dataset
  schema/reproducibility, SQL execution cross-checked against Python,
  and dashboard wiring.
- Professional README, Dockerfile + docker-compose, GitHub Actions CI
  (Python 3.10–3.12), MIT LICENSE, this changelog, expanded `.gitignore`.

### Changed
- Report regenerated as `report/REPORT.md` with executive summary,
  methodology, quantified findings, limitations and recommendations;
  six SVG charts (median-based, trend lines) replace the original three.

## [1.0.0] — 2026-12-17

### Added
- Initial portfolio version: 150-row synthetic sample, basic SQL
  aggregations, three SVG bar charts, Markdown findings, 3 unit tests.
