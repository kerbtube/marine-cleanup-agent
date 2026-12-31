"""V0.1 — read-only checks against the actual team modules."""
import re
import unittest
from pathlib import Path
from unittest.mock import patch

import evaluate
import plan_tools
import rag
import weather


class Baseline(unittest.TestCase):
    def test_team_files(self):
        for name in ("plan.csv", "teams.csv", "zones.csv"):
            self.assertTrue((plan_tools.DATA_DIR / name).is_file(), "가상 대체 데이터 사용 금지")
        rows = evaluate.read_csv(evaluate.CASES_FILE)
        self.assertEqual(evaluate.check_cases(rows), [])
        self.assertEqual(len(rows), 12)

    def test_all_guidelines_readable(self):
        files = sorted(rag.DOCS_DIR.glob("*.txt"))
        self.assertEqual(len(files), 10)
        for f in files:
            with self.subTest(file=f.name), patch.object(Path, "glob", return_value=[f]):
                chunks = rag.load_chunks()
                self.assertTrue(chunks)
                for c in chunks:
                    self.assertTrue(all(c[k].strip() for k in ("text", "source", "article")))

    def test_forecast_not_configured(self):
        with patch.dict(weather.os.environ, {"KMA_NX": "", "KMA_NY": ""}), patch.object(weather, "urlopen") as url:
            self.assertEqual(weather.get_weather("목"), dict(ok=False, day="목", wind_ms=None, rain_prob=None))
            url.assert_not_called()


def calculation(case):
    title, plan, workers, expected, numbers = case
    def test(self):
        result = evaluate.call_check_plan(plan_tools.check_plan, plan, workers)
        self.assertIs(result["ok"], expected, title)
        for value in numbers:
            self.assertRegex(" ".join(result["problems"]), rf"(?<!\d){re.escape(value)}(?!\d)", title)
    return test


for index, case in enumerate(evaluate.PLAN_CHECKS, 1):
    setattr(Baseline, f"test_team_calculation_{index:02}", calculation(case))
