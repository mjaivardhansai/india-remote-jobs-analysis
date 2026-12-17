"""Dataset schema/size/reproducibility tests (synthetic data)."""
import csv
import sys
import unittest
from collections import Counter
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import analysis  # noqa: E402
import generate_dataset  # noqa: E402


class TestDatasetFile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with analysis.CSV_PATH.open(newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            cls.fieldnames = reader.fieldnames
            cls.raw = list(reader)
        cls.clean, cls.quality = analysis.clean_rows(cls.raw)

    def test_schema_exact(self):
        self.assertEqual(self.fieldnames, generate_dataset.FIELDS)
        for col in ("job_id", "role", "company_type", "city", "work_mode",
                    "experience_years", "experience_band", "skills",
                    "salary_lpa", "posted_date", "applicants", "education",
                    "industry"):
            self.assertIn(col, self.fieldnames)

    def test_size_at_least_2000_clean_rows(self):
        self.assertGreaterEqual(len(self.raw), 2000)
        self.assertGreaterEqual(len(self.clean), 2000)

    def test_dates_span_twelve_months_of_2026(self):
        months = {r["posted_date"][:7] for r in self.clean}
        self.assertEqual(months, {f"2026-{m:02d}" for m in range(1, 13)})
        for r in self.clean:
            self.assertEqual(date.fromisoformat(r["posted_date"]).year, 2026)

    def test_clean_values_in_range_and_typed(self):
        ids = [r["job_id"] for r in self.clean]
        self.assertEqual(len(ids), len(set(ids)), "job_id must be unique")
        for r in self.clean:
            self.assertIsInstance(r["experience_years"], int)
            self.assertTrue(0 <= r["experience_years"] <= 12)
            self.assertGreaterEqual(r["applicants"], 0)
            if r["salary_lpa"] is not None:
                self.assertTrue(1.0 <= r["salary_lpa"] <= 100.0)
            self.assertIn(r["work_mode"], {"Remote", "Hybrid", "On-site"})
            self.assertIn(r["experience_band"], analysis.BAND_ORDER)
            self.assertGreaterEqual(len(analysis.skill_list(r)), 2)

    def test_richness_of_dimensions(self):
        self.assertGreaterEqual(len({r["role"] for r in self.clean}), 10)
        self.assertGreaterEqual(len({r["city"] for r in self.clean}), 7)
        self.assertGreaterEqual(len({r["industry"] for r in self.clean}), 8)
        self.assertGreaterEqual(
            len({r["company_type"] for r in self.clean}), 4)
        skills = Counter(s for r in self.clean
                         for s in analysis.skill_list(r))
        self.assertGreaterEqual(len(skills), 20)

    def test_clearly_synthetic_companies(self):
        for r in self.clean:
            self.assertTrue(r["company_name"].startswith("Sample Company"))

    def test_dirt_was_present_and_handled(self):
        # The generator plants duplicates/missing values; cleaning must
        # report them rather than silently pass.
        self.assertGreater(self.quality["counters"]["duplicates_removed"], 0)
        self.assertGreater(self.quality["counters"]["salary_missing"], 0)
        self.assertGreater(self.quality["retention_pct"], 95)
        self.assertGreater(self.quality["salary_coverage_pct"], 95)


class TestGenerator(unittest.TestCase):
    def test_reproducible_with_same_seed(self):
        a = generate_dataset.generate(rows=200, seed=123)
        b = generate_dataset.generate(rows=200, seed=123)
        self.assertEqual(a, b)

    def test_different_seed_differs(self):
        a = generate_dataset.generate(rows=200, seed=123)
        b = generate_dataset.generate(rows=200, seed=456)
        self.assertNotEqual(a, b)

    def test_experience_band_boundaries(self):
        band = generate_dataset.experience_band
        self.assertEqual(band(0), "0-1 years (Entry)")
        self.assertEqual(band(1), "0-1 years (Entry)")
        self.assertEqual(band(3), "2-3 years")
        self.assertEqual(band(5), "4-5 years")
        self.assertEqual(band(8), "6-8 years")
        self.assertEqual(band(12), "9+ years")


if __name__ == "__main__":
    unittest.main()
