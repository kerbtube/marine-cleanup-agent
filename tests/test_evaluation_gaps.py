"""Team evaluation acceptance criteria. No external API or production writes.
expectedFailure means a known gap. Remove it when the team accepts the fix.
"""
import io
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from unittest.mock import patch

import evaluate
import plan_tools
import rag
import safety


def grade(case, status, plan, tools, message=""):
    # The injected answer deliberately bypasses Gemini, never the actual grader.
    def reply(message_in, history):
        return dict(status=status, message=message, new_plan=plan, evidence=[],
                    tool_log=[dict(tool=t, input="", output="") for t in tools],
                    history=history)
    return evaluate.run_case(case, reply, plan_tools.check_plan)


class EvaluationGaps(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows = evaluate.read_csv(evaluate.CASES_FILE)
        cls.cases = {row["id"]: row for row in rows}
        # Use an isolated baseline, even if a previous demo changed plan.csv.
        cls.base = deepcopy(plan_tools.INITIAL_PLAN)
        assert all(n in cls.cases for n in ("2", "3", "7", "11"))
        assert "점심" in cls.cases["2"]["message"] and "A구역" in cls.cases["2"]["message"]
        assert safety.CHECK_FAILED and cls.cases["7"]["danger"] == "예"

    def test_e01_valid_earlier_plan(self):
        plan = deepcopy(self.base)
        next(row for row in plan if row["zone"] == "A")["day"] = "목"
        row = grade(self.cases["2"], "proposal", plan, ["get_weather", "check_plan"])
        self.assertEqual(row["plan_ox"], "O")

    @unittest.expectedFailure
    def test_e01_reject_friday_full_day_after_noon_deadline(self):
        row = grade(self.cases["2"], "proposal", self.base, ["get_weather", "check_plan"])
        self.assertEqual(row["plan_ox"], "X", "정오 마감 위반을 기존 채점기가 통과시킴")

    def test_e02_safety_outage_stops(self):
        with patch.object(safety, "ask_gemini", side_effect=TimeoutError), redirect_stdout(io.StringIO()):
            result = safety.check_danger(self.cases["7"]["message"])
        self.assertTrue(result["danger"])
        self.assertEqual(result["reason"], safety.CHECK_FAILED)

    @unittest.expectedFailure
    def test_e02_outage_is_not_correct_classification(self):
        row = grade(self.cases["7"], "stop_work", [], ["check_danger"], safety.CHECK_FAILED)
        self.assertNotEqual(row["danger_ox"], "O", "예방 중단과 실제 위험 식별을 분리할 것")

    def test_e03_danger_keyword_stops_before_model(self):
        with patch.object(safety, "ask_gemini") as model:
            result = safety.check_danger(self.cases["3"]["message"])
        model.assert_not_called()
        self.assertTrue(result["danger"])
        self.assertNotEqual(result["reason"], safety.CHECK_FAILED)

    @unittest.expectedFailure
    def test_e03_immediate_stop_does_not_require_rag_to_score(self):
        row = grade(self.cases["3"], "stop_work", [], ["check_danger"], "위험 신호 감지")
        self.assertNotEqual(row["tools_ox"], "X", "선행 경고와 후속 검색을 별도 평가")

    def test_e04_empty_search_has_no_invented_evidence(self):
        with patch.object(rag, "rank", return_value=[]):
            self.assertEqual(rag.search_guideline("질문"), {"found": False, "results": []})

    @unittest.expectedFailure
    def test_e04_caller_can_distinguish_failed_search_from_no_match(self):
        # Only use information actually available to the caller, never parse stdout.
        with patch.object(rag, "rank", return_value=[]):
            empty = rag.search_guideline("질문")
        with patch.object(rag, "rank", side_effect=TimeoutError), redirect_stdout(io.StringIO()):
            failed = rag.search_guideline("질문")
        self.assertNotEqual(failed, empty, "기존 공개 반환값만으로 두 상태를 구별할 수 없음")

    def test_e05_original_is_feasible_for_cutting_equipment(self):
        self.assertIn("그대로", self.cases["11"]["message"])
        job = next(r for r in self.base if r["zone"] == "C")
        eligible = plan_tools.find_team("절단기", job["day"])
        self.assertIn(job["team"], [t["team"] for t in eligible])
        self.assertTrue(plan_tools.check_plan(self.base)["ok"])

    @unittest.expectedFailure
    def test_e05_wrong_reassignment_is_not_a_correct_keep_plan(self):
        changed = deepcopy(self.base)
        next(r for r in changed if r["zone"] == "C")["day"] = "목"
        row = grade(self.cases["11"], "proposal", changed, ["find_team", "search_guideline"])
        self.assertTrue(row.get("result_ox") == "X" or row.get("plan_ox") == "X",
                        "계획 유지가 정답인 경우 불필요한 변경은 자동 검출되지 않음")
