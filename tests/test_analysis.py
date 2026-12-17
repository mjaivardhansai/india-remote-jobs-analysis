"""Unit tests for statistics, cleaning and summary logic (synthetic data)."""
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import analysis  # noqa: E402


def raw_row(**overrides):
    row = {
        "job_id": "1", "role": "Data Analyst",
        "company_name": "Sample Company 01", "company_type": "Startup",
        "city": "Bengaluru", "work_mode": "Remote",
        "experience_years": "1", "experience_band": "0-1 years (Entry)",
        "skills": "SQL; Python", "salary_lpa": "6.5",
        "posted_date": "2026-03-15", "applicants": "300",
        "education": "Bachelor's", "industry": "Fintech",
    }
    row.update(overrides)
    return row


class TestPercentile(unittest.TestCase):
    def test_median_and_quartiles(self):
        data = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
        self.assertAlmostEqual(analysis.percentile(data, 50), 5.5)
        self.assertAlmostEqual(analysis.percentile(data, 25), 3.25)
        self.assertAlmostEqual(analysis.percentile(data, 75), 7.75)
        self.assertAlmostEqual(analysis.percentile(data, 90), 9.1)
        self.assertAlmostEqual(analysis.percentile(data, 0), 1)
        self.assertAlmostEqual(analysis.percentile(data, 100), 10)

    def test_single_value_and_unsorted_input(self):
        self.assertEqual(analysis.percentile([7], 90), 7.0)
        self.assertAlmostEqual(analysis.median([9, 1, 5]), 5.0)

    def test_invalid_inputs_raise(self):
        with self.assertRaises(ValueError):
            analysis.percentile([], 50)
        with self.assertRaises(ValueError):
            analysis.percentile([1, 2], 101)


class TestCorrelationAndRegression(unittest.TestCase):
    def test_perfect_positive_correlation(self):
        self.assertAlmostEqual(
            analysis.correlation([1, 2, 3, 4], [2, 4, 6, 8]), 1.0)

    def test_perfect_negative_correlation(self):
        self.assertAlmostEqual(
            analysis.correlation([1, 2, 3, 4], [8, 6, 4, 2]), -1.0)

    def test_correlation_ignores_none(self):
        r = analysis.correlation([1, 2, 3, None], [2, 4, 6, 99])
        self.assertAlmostEqual(r, 1.0)

    def test_regression_recovers_known_line(self):
        xs = list(range(10))
        ys = [3 + 2 * x for x in xs]
        fit = analysis.linear_regression(xs, ys)
        self.assertAlmostEqual(fit["slope"], 2.0)
        self.assertAlmostEqual(fit["intercept"], 3.0)
        self.assertAlmostEqual(fit["r_squared"], 1.0)
        self.assertEqual(fit["n"], 10)

    def test_regression_r_squared_bounds_on_noisy_data(self):
        fit = analysis.linear_regression(
            [0, 1, 2, 3, 4, 5], [5.1, 6.0, 6.4, 7.9, 8.2, 9.5])
        self.assertGreater(fit["slope"], 0)
        self.assertTrue(0 < fit["r_squared"] < 1)
        self.assertGreater(fit["residual_std"], 0)

    def test_regression_rejects_zero_variance(self):
        with self.assertRaises(ValueError):
            analysis.linear_regression([2, 2, 2], [1, 2, 3])


class TestCleaning(unittest.TestCase):
    def test_dedupe_keeps_first(self):
        rows = [raw_row(), raw_row(), raw_row(job_id="2")]
        clean, quality = analysis.clean_rows(rows)
        self.assertEqual(len(clean), 2)
        self.assertEqual(quality["counters"]["duplicates_removed"], 1)

    def test_missing_salary_kept_as_none(self):
        clean, quality = analysis.clean_rows([raw_row(salary_lpa="")])
        self.assertEqual(len(clean), 1)
        self.assertIsNone(clean[0]["salary_lpa"])
        self.assertEqual(quality["salary_coverage_pct"], 0.0)

    def test_out_of_range_salary_nulled_not_dropped(self):
        for bad in ("-5", "0", "999"):
            clean, _ = analysis.clean_rows([raw_row(salary_lpa=bad)])
            self.assertIsNone(clean[0]["salary_lpa"], bad)

    def test_case_and_whitespace_canonicalised(self):
        clean, _ = analysis.clean_rows(
            [raw_row(city="  bengaluru ", work_mode="REMOTE")])
        self.assertEqual(clean[0]["city"], "Bengaluru")
        self.assertEqual(clean[0]["work_mode"], "Remote")

    def test_missing_education_filled(self):
        clean, _ = analysis.clean_rows([raw_row(education="")])
        self.assertEqual(clean[0]["education"], "Not specified")

    def test_bad_date_and_missing_role_dropped(self):
        rows = [raw_row(posted_date="not-a-date"),
                raw_row(job_id="2", role=""),
                raw_row(job_id="3")]
        clean, quality = analysis.clean_rows(rows)
        self.assertEqual([r["job_id"] for r in clean], [3])
        self.assertEqual(quality["rows_dropped"], 2)

    def test_band_recomputed_from_years(self):
        clean, quality = analysis.clean_rows(
            [raw_row(experience_years="7", experience_band="0-1 years (Entry)")])
        self.assertEqual(clean[0]["experience_band"], "6-8 years")
        self.assertEqual(quality["counters"]["band_corrected"], 1)

    def test_quality_report_shape(self):
        _, quality = analysis.clean_rows([raw_row()])
        self.assertEqual(quality["raw_rows"], 1)
        self.assertEqual(quality["clean_rows"], 1)
        for check in quality["checks"]:
            self.assertIn("passed", check)
            self.assertIn("failed", check)
            self.assertIn("action", check)


class TestCooccurrence(unittest.TestCase):
    def test_pairs_counts_and_lift(self):
        rows = [{"skills": "SQL; Python"}, {"skills": "SQL; Python"},
                {"skills": "SQL; Excel"}, {"skills": "Java"}]
        pairs = analysis.skill_cooccurrence(rows)
        top = pairs[0]
        self.assertEqual(top["pair"], "Python + SQL")
        self.assertEqual(top["count"], 2)
        # P(pair)=.5, P(SQL)=.75, P(Python)=.5 -> lift=.5/(.375)=1.33
        self.assertAlmostEqual(top["lift"], 1.33, places=2)

    def test_duplicate_skill_in_row_counted_once(self):
        pairs = analysis.skill_cooccurrence([{"skills": "SQL; SQL; Python"}])
        self.assertEqual(pairs[0]["count"], 1)


class TestSummaryAndCharts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.quality = analysis.clean_rows(analysis.load_raw())
        cls.summary = analysis.summarise(cls.rows)

    def test_summary_sections_present(self):
        s = self.summary
        for key in ("by_role", "by_experience_band", "by_city", "monthly",
                    "top_skills", "skill_cooccurrence", "entry_level_funnel",
                    "correlations", "regression_salary_on_experience",
                    "forecast_next_3_months"):
            self.assertIn(key, s)
        self.assertEqual(len(s["monthly"]), 12)
        self.assertEqual(len(s["forecast_next_3_months"]), 3)
        self.assertEqual(len(s["by_experience_band"]), 5)

    def test_planted_signals_recovered(self):
        s = self.summary
        # Generator plants: pay rises with experience; remote share falls;
        # posting volume grows. The pipeline must recover all three.
        self.assertGreater(s["correlations"]["experience_vs_salary"], 0.5)
        self.assertGreater(
            s["regression_salary_on_experience"]["slope"], 0.5)
        self.assertLess(s["remote_share_trend"]["slope"], 0)
        self.assertGreater(s["monthly_postings_trend"]["slope"], 0)
        medians = [b["median"] for b in s["by_experience_band"]]
        self.assertEqual(medians, sorted(medians))

    def test_funnel_is_monotonically_shrinking(self):
        counts = [f["count"] for f in self.summary["entry_level_funnel"]]
        self.assertEqual(counts, sorted(counts, reverse=True))
        self.assertEqual(counts[0], self.summary["total_postings"])

    def test_percentile_ordering_everywhere(self):
        for section in ("by_role", "by_experience_band", "by_city"):
            for group in self.summary[section]:
                self.assertLessEqual(group["p25"], group["median"])
                self.assertLessEqual(group["median"], group["p75"])
                self.assertLessEqual(group["p75"], group["p90"])

    def test_charts_are_well_formed_svg(self):
        bar = analysis.bar_chart_svg("T & <x>", ["A", "B"], [3, 5], " LPA")
        self.assertTrue(bar.startswith("<svg"))
        self.assertIn("T &amp; &lt;x&gt;", bar)
        line = analysis.line_chart_svg(
            "Trend", ["2026-01", "2026-02"], [10, 20], [11, 19], "%")
        self.assertIn("polyline", line)
        self.assertFalse(math.isnan(self.summary["overall_salary"]["median"]))


if __name__ == "__main__":
    unittest.main()
