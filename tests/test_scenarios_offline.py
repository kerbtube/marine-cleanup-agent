"""V0.9: test_cases.csv 12건 오프라인 파이프라인·검증기·채점기 회귀 테스트.

주의: 실제 LLM 성능 검증이 아니다. 스크립트된 Mock 모델 응답을 실제
agent 그래프, 실제 plan_tools, 실제 Python 검증기, 실제 evaluate 채점기에 통과시켜
전체 파이프라인 계약과 E01~E05 기준을 확인한다.
"""
from copy import deepcopy
import csv
import json
from pathlib import Path
import unittest
from unittest.mock import Mock

from google.genai import types
import agent
import evaluate
import plan_tools
import rag
import safety

ROOT = Path(__file__).resolve().parents[1]


def _base_plan():
    with (ROOT / "data" / "plan.csv").open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _with_zone(plan, zone, **updates):
    copied = deepcopy(plan)
    for row in copied:
        if row["zone"] == zone:
            row.update(updates)
    return copied


def _response(*parts):
    return types.GenerateContentResponse(candidates=[
        types.Candidate(content=types.Content(role="model", parts=list(parts)))
    ])


def _call(name, args, call_id=None):
    return types.Part(function_call=types.FunctionCall(name=name, args=args, id=call_id))


def _final(status, message, plan=None, constraints=None):
    payload = {"status": status, "message": message, "new_plan": plan or []}
    if constraints is not None:
        payload["constraints"] = constraints
    return _response(types.Part(text=json.dumps(payload, ensure_ascii=False)))


class OfflineScenariosTests(unittest.TestCase):
    def setUp(self):
        agent._PROPOSALS.clear()
        self.base = _base_plan()
        self.cases = {row["id"]: row for row in evaluate.read_csv(evaluate.CASES_FILE)}
        self.chunk = rag.load_chunks()[0]

    def tearDown(self):
        agent._PROPOSALS.clear()

    def _handlers(self, case_id):
        def get_weather(day):
            if case_id == "10" and day == "금":
                return {"ok": True, "day": day, "wind_ms": 4.0, "rain_prob": 80}
            return {"ok": True, "day": day, "wind_ms": 4.0, "rain_prob": 10}

        return {
            "search_guideline": lambda question: {"found": True, "results": [self.chunk]},
            "find_team": plan_tools.find_team,
            "check_plan": plan_tools.check_plan,
            "get_weather": get_weather,
        }

    def _run_case(self, case_id, responses, *, expect_model_unused=False):
        case = self.cases[case_id]
        model = Mock()
        model.generate_content.side_effect = list(responses)

        def safety_fn(msg):
            if safety.find_danger_words(msg):
                return safety.check_danger(msg)  # 키워드 경로라 외부 API 없음
            if case["danger"].strip() == "예":
                return {"danger": True, "reason": "현장 안전 위험 감지(오프라인 판정 대체)"}
            return {"danger": False, "reason": "위험 요소 없음"}

        def runner(message, history):
            return agent._run_agent(
                message, history,
                model=model,
                safety_fn=safety_fn,
                tools=self._handlers(case_id),
            )

        row = evaluate.run_case(case, runner, plan_tools.check_plan)
        if expect_model_unused:
            model.generate_content.assert_not_called()
        return row

    def test_all_12_scenarios_pipeline(self):
        swapped_ac = _with_zone(_with_zone(self.base, "A", team="3팀"), "C", team="1팀")
        a_thu = _with_zone(self.base, "A", day="목")
        b_team3 = _with_zone(self.base, "B", team="3팀")
        b_thu = _with_zone(self.base, "B", day="목")

        scripts = {
            "1": ("proposal", [
                _response(_call("search_guideline", {"question": "엉킨 폐그물"}, "s1")),
                _response(_call("find_team", {"equipment": "절단기", "day": "금"}, "f1")),
                _response(_call("check_plan", {"plan": swapped_ac, "workers": {"1팀": 3}}, "c1")),
                _final("proposal", "A는 3팀, C는 1팀으로 교환합니다.", swapped_ac, {
                    "workers": [{"team": "1팀", "count": 3, "days": ["금"]}],
                    "equipment": [{"zone": "A", "item": "절단기"}],
                }),
            ], False),
            "2": ("proposal", [
                _response(_call("get_weather", {"day": "목"}, "w1")),
                _response(_call("check_plan", {"plan": a_thu}, "c1")),
                _final("proposal", "A구역을 목요일 종일로 이동합니다.", a_thu, {
                    "deadlines": [{"zone": "A", "day": "금", "part": "오전"}],
                }),
            ], False),
            "3": ("stop_work", [], True),
            "4": ("proposal", [
                _response(_call("find_team", {"day": "금"}, "f1")),
                _response(_call("check_plan", {"plan": b_team3}, "c1")),
                _final("proposal", "B구역을 금요일 3팀에 배정합니다.", b_team3, {
                    "absent": [{"team": "2팀", "days": ["금"]}],
                }),
            ], False),
            "5": ("stop_work", [], True),
            "6": ("handover", [
                _response(_call("find_team", {"day": "목"}, "f1")),
                _response(_call("check_plan", {"plan": _with_zone(self.base, "A", team="2팀", day="목")}, "c1")),
                _final("handover", "2팀 한도 200kg으로 A구역 300kg 처리 불가하여 인계합니다."),
            ], False),
            "7": ("stop_work", [], True),
            "8": ("stop_work", [], True),
            "9": ("need_info", [
                _response(_call("ask_field", {"question": "어느 구역에 쓰레기가 얼마나 늘었나요?"}, "a1")),
            ], False),
            "10": ("proposal", [
                _response(_call("get_weather", {"day": "금"}, "w1")),
                _response(_call("get_weather", {"day": "목"}, "w2")),
                _response(_call("check_plan", {"plan": b_thu}, "c1")),
                _final("proposal", "B구역을 목요일 2팀으로 이동합니다.", b_thu, {}),
            ], False),
            "11": ("proposal", [
                _response(_call("search_guideline", {"question": "밧줄 절단"}, "s1")),
                _response(_call("find_team", {"equipment": "절단기", "day": "금"}, "f1")),
                _final("proposal", "3팀에 절단기가 있어 기존 계획을 유지합니다.", self.base, {
                    "equipment": [{"zone": "C", "item": "절단기"}],
                }),
            ], False),
            "12": ("proposal", [
                _response(_call("find_team", {"day": "금"}, "f1")),
                _response(_call("check_plan", {"plan": swapped_ac, "workers": {"1팀": 2}}, "c1")),
                _final("proposal", "1팀 2명(한도 150kg) 기준 A와 C를 교환합니다.", swapped_ac, {
                    "workers": [{"team": "1팀", "count": 2}],
                }),
            ], False),
        }

        self.assertEqual(set(scripts), {str(i) for i in range(1, 13)})
        for case_id, (expected_status, responses, unused) in scripts.items():
            with self.subTest(case_id=case_id):
                row = self._run_case(case_id, responses, expect_model_unused=unused)
                self.assertEqual(row["status"], expected_status, row)
                self.assertEqual(row["danger_ox"], "O", row)
                self.assertEqual(row["tools_ox"], "O", row)
                if expected_status == "proposal":
                    self.assertEqual(row["plan_ox"], "O", row)

    def test_negative_case_2_friday_full_day_blocked(self):
        row = self._run_case("2", [
            _final("proposal", "금요일 종일 유지", self.base, {
                "deadlines": [{"zone": "A", "day": "금", "part": "오전"}],
            }),
            _final("handover", "마감 위반으로 인계"),
        ])
        self.assertEqual(row["status"], "handover")

    def test_negative_case_4_absent_team_blocked(self):
        row = self._run_case("4", [
            _final("proposal", "B 2팀 금 유지", self.base, {
                "absent": [{"team": "2팀", "days": ["금"]}],
            }),
            _final("handover", "결근 팀 배정 불가로 인계"),
        ])
        self.assertEqual(row["status"], "handover")

    def test_negative_case_12_overloaded_reduced_team_blocked(self):
        row = self._run_case("12", [
            _final("proposal", "A 1팀 2명 유지", self.base, {
                "workers": [{"team": "1팀", "count": 2}],
            }),
            _final("handover", "한도 초과로 인계"),
        ])
        self.assertEqual(row["status"], "handover")


if __name__ == "__main__":
    unittest.main()
