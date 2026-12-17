"""Execute every query in queries.sql against the generated SQLite DB.

Also cross-checks SQL results against the Python analysis so the two
implementations cannot silently drift apart.
"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import analysis  # noqa: E402

BASE = Path(__file__).parent.parent


def load_queries() -> list[str]:
    """Split queries.sql into statements.

    A naive split on ';' would break the ';' string literals used by the
    recursive skill-explosion CTEs, so use sqlite3.complete_statement.
    """
    import sqlite3

    text = (BASE / "queries.sql").read_text(encoding="utf-8")
    code = "\n".join(line for line in text.splitlines()
                     if not line.strip().startswith("--"))
    queries, buffer = [], ""
    for line in code.splitlines(keepends=True):
        buffer += line
        if sqlite3.complete_statement(buffer):
            if buffer.strip().strip(";").strip():
                queries.append(buffer.strip())
            buffer = ""
    if buffer.strip():
        queries.append(buffer.strip())
    return queries


class TestQueriesSql(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, _ = analysis.clean_rows(analysis.load_raw())
        cls.conn = analysis.load_db(cls.rows)  # in-memory, from clean rows
        cls.queries = load_queries()
        cls.summary = analysis.summarise(cls.rows)

    def test_at_least_ten_queries(self):
        self.assertGreaterEqual(len(self.queries), 10)

    def test_every_query_executes_and_returns_rows(self):
        for i, query in enumerate(self.queries, 1):
            with self.subTest(query=i):
                result = self.conn.execute(query).fetchall()
                self.assertGreater(len(result), 0, f"query {i} empty")

    def test_advanced_sql_features_present(self):
        sql = (BASE / "queries.sql").read_text(encoding="utf-8").upper()
        for feature in ("WITH RECURSIVE", "ROW_NUMBER()", "RANK()",
                        "DENSE_RANK()", "LAG(", "OVER (", "PARTITION BY"):
            self.assertIn(feature, sql)

    def test_monthly_trend_matches_python(self):
        result = self.conn.execute(self.queries[0]).fetchall()
        self.assertEqual(len(result), 12)
        self.assertEqual(result[-1][5], len(self.rows))  # running total
        self.assertEqual([r[1] for r in result],
                         [m["postings"] for m in self.summary["monthly"]])

    def test_role_percentiles_close_to_python(self):
        result = {r[0]: r for r in self.conn.execute(self.queries[1])}
        for role in self.summary["by_role"]:
            sql_median = result[role["group"]][3]
            # SQL uses nearest-rank; Python interpolates. Allow small gap.
            self.assertAlmostEqual(sql_median, role["median"], delta=0.6,
                                   msg=role["group"])
            p25, median, p75, p90 = result[role["group"]][2:6]
            self.assertLessEqual(p25, median)
            self.assertLessEqual(median, p75)
            self.assertLessEqual(p75, p90)

    def test_skill_explosion_top_skill_matches_python(self):
        result = self.conn.execute(self.queries[3]).fetchall()
        top = self.summary["top_skills"][0]
        self.assertEqual(result[0][0], top["skill"])
        self.assertEqual(result[0][1], top["mentions"])

    def test_cooccurrence_top_pair_matches_python(self):
        result = self.conn.execute(self.queries[4]).fetchall()
        top = self.summary["skill_cooccurrence"][0]
        self.assertEqual({result[0][0], result[0][1]},
                         {top["skill_a"], top["skill_b"]})
        self.assertEqual(result[0][2], top["count"])
        self.assertAlmostEqual(result[0][4], top["lift"], delta=0.02)

    def test_funnel_matches_python(self):
        result = self.conn.execute(self.queries[5]).fetchall()
        self.assertEqual([r[1] for r in result],
                         [f["count"] for f in
                          self.summary["entry_level_funnel"]])

    def test_no_external_or_destructive_sql(self):
        sql = (BASE / "queries.sql").read_text(encoding="utf-8").upper()
        self.assertIsNone(re.search(
            r"\b(DROP|DELETE|UPDATE|INSERT|ATTACH|PRAGMA)\b", sql))


class TestDashboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (BASE / "report" / "dashboard.html").read_text(
            encoding="utf-8")

    def test_dashboard_exists_self_contained_with_data(self):
        self.assertIn("SYNTHETIC DATA", self.html)
        self.assertIn('id="data"', self.html)
        self.assertIn("Sample Company", self.html)
        self.assertGreater(len(self.html), 100_000)
        # No external CDN / network resources.
        self.assertNotRegex(self.html, r'(src|href)\s*=\s*"https?://')

    def test_dashboard_filters_and_charts_wired(self):
        for element_id in ("f-role", "f-mode", "f-band", "reset",
                           "k-postings", "k-median", "k-remote",
                           "c-role", "c-band", "c-remote", "c-volume",
                           "c-skills", "c-city"):
            self.assertIn(f'id="{element_id}"', self.html)
        self.assertIn("addEventListener('change',render)", self.html)
        self.assertIn("function render()", self.html)


if __name__ == "__main__":
    unittest.main()
