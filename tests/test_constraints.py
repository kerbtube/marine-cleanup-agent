"""V0.5: 계획 후보 결정론적 검증 및 수정 재시도 오프라인 테스트.

실제 plan_tools.find_team/check_plan과 agent 검증 로직을 실행하고,
모델 응답과 안전·기상 외부 호출만 Mock으로 대체한다.
"""
from copy import deepcopy
import csv
import json
from pathlib import Path
import unittest
from unittest.mock import Mock

from google.genai import types
import agent
from plan_tools import check_plan, find_team

ROOT = Path(__file__).resolve().parents[1]
SAFE = {"danger": False, "reason": "위험 보고 없음"}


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


def _final(status="handover", message="안내", plan=None, constraints=None):
    payload = {"status": status, "message": message, "new_plan": plan or []}
    if constraints is not None:
        payload["constraints"] = constraints
    return _response(types.Part(text=json.dumps(payload, ensure_ascii=False)))


def _call(name, args, call_id=None):
    return types.Part(function_call=types.FunctionCall(name=name, args=args, id=call_id))


def _handlers(weather_map=None):
    weather_map = weather_map or {}
    return {
        "find_team": find_team,
        "check_plan": check_plan,
        "search_guideline": lambda question: {"found": False, "results": []},
        "get_weather": lambda day: weather_map.get(
            day, {"ok": False, "day": day, "wind_ms": None, "rain_prob": None}
        ),
    }


def _run(*responses, weather_map=None):
    model = Mock()
    model.generate_content.side_effect = list(responses)
    result = agent._run_agent(
        "현장 조건 변경",
        [],
        model=model,
        safety_fn=Mock(return_value=SAFE),
        tools=_handlers(weather_map),
    )
    return result, model


class ConstraintTests(unittest.TestCase):
    def setUp(self):
        self.base = _base_plan()
        self.handlers = _handlers()

    def test_e01_deadline_rejects_friday_full_day_and_accepts_thursday(self):
        constraints = agent._parse_constraints({
            "deadlines": [{"zone": "A", "day": "금", "part": "오전"}]
        })
        bad_problems, _ = agent._validate_plan(self.base, constraints, self.handlers, {}, self.base)
        self.assertTrue(any("마감" in p for p in bad_problems))

        thursday_plan = _with_zone(self.base, "A", day="목", part="종일")
        ok_problems, warnings = agent._validate_plan(
            thursday_plan, constraints, self.handlers, {}, self.base
        )
        self.assertEqual(ok_problems, [])
        self.assertTrue(any("미확인" in w for w in warnings))

    def test_friday_only_worker_reduction_does_not_hit_thursday(self):
        thursday_plan = _with_zone(self.base, "A", day="목", part="종일")
        friday_only = agent._parse_constraints({
            "workers": [{"team": "1팀", "count": 3, "days": ["금"]}]
        })
        problems, _ = agent._validate_plan(thursday_plan, friday_only, self.handlers, {}, self.base)
        self.assertEqual(problems, [])

        all_days = agent._parse_constraints({
            "workers": [{"team": "1팀", "count": 3}]
        })
        problems_all, _ = agent._validate_plan(thursday_plan, all_days, self.handlers, {}, self.base)
        self.assertTrue(any("225" in p for p in problems_all))

    def test_equipment_constraint_rejects_team_without_cutter_and_accepts_team3(self):
        constraints = agent._parse_constraints({
            "equipment": [{"zone": "A", "item": "절단기"}]
        })
        bad_problems, _ = agent._validate_plan(self.base, constraints, self.handlers, {}, self.base)
        self.assertTrue(any("절단기" in p for p in bad_problems))

        swapped = _with_zone(_with_zone(self.base, "A", team="3팀"), "C", team="1팀")
        ok_problems, _ = agent._validate_plan(swapped, constraints, self.handlers, {}, self.base)
        self.assertEqual(ok_problems, [])

    def test_absent_constraint_blocks_assigned_day(self):
        constraints = agent._parse_constraints({
            "absent": [{"team": "2팀", "days": ["금"]}]
        })
        problems, _ = agent._validate_plan(self.base, constraints, self.handlers, {}, self.base)
        self.assertTrue(any("2팀" in p and "금" in p for p in problems))

    def test_missing_and_duplicate_zones_fail_via_check_plan(self):
        empty = agent._parse_constraints({})
        missing_problems, _ = agent._validate_plan(self.base[:2], empty, self.handlers, {}, self.base)
        self.assertTrue(any("누락" in p for p in missing_problems))

        dup = deepcopy(self.base)
        dup[2]["zone"] = "A"
        dup_problems, _ = agent._validate_plan(dup, empty, self.handlers, {}, self.base)
        self.assertTrue(any("중복" in p for p in dup_problems))

    def test_weather_wind_limit_blocks_and_missing_warns_only(self):
        empty = agent._parse_constraints({})
        thursday_plan = _with_zone(self.base, "A", day="목")
        high_wind = {"목": {"ok": True, "day": "목", "wind_ms": 12.0, "rain_prob": 10}}
        problems, warnings = agent._validate_plan(
            thursday_plan, empty, self.handlers, high_wind, self.base
        )
        self.assertTrue(any("12" in p and "순간풍속 아님" in p for p in problems))
        self.assertTrue(any("강수확률은 강수량이 아님" in w for w in warnings))

        ok_problems, ok_warnings = agent._validate_plan(
            thursday_plan, empty, self.handlers, {}, self.base
        )
        self.assertEqual(ok_problems, [])
        self.assertTrue(any("기상 예보 미확인" in w for w in ok_warnings))

    def test_invalid_proposal_retries_and_then_returns_verified_proposal(self):
        bad_plan = _with_zone(self.base, "A", team="3팀")  # A+C 400kg 초과
        good_plan = _with_zone(_with_zone(self.base, "A", team="3팀"), "C", team="1팀")
        constraints = {
            "workers": [{"team": "1팀", "count": 3, "days": ["금"]}],
            "equipment": [{"zone": "A", "item": "절단기"}],
        }
        result, model = _run(
            _final("proposal", "초안", bad_plan, constraints),
            _final("proposal", "수정 완료", good_plan, constraints),
        )
        self.assertEqual(result["status"], "proposal")
        self.assertEqual(len(result["new_plan"]), 3)
        self.assertEqual(agent._fingerprint(result["new_plan"]), agent._fingerprint(good_plan))
        self.assertEqual(model.generate_content.call_count, 2)
        final_checks = [x for x in result["tool_log"] if x["tool"] == "final_check"]
        self.assertEqual(len(final_checks), 2)
        self.assertFalse(json.loads(final_checks[0]["output"])["ok"])
        self.assertTrue(json.loads(final_checks[1]["output"])["ok"])

    def test_repeated_failed_proposal_stops_with_handover(self):
        bad_plan = _with_zone(self.base, "A", team="3팀")
        constraints = {"equipment": [{"zone": "A", "item": "절단기"}]}
        result, model = _run(
            _final("proposal", "초안", bad_plan, constraints),
            _final("proposal", "재제출", bad_plan, constraints),
        )
        self.assertEqual(result["status"], "handover")
        self.assertEqual(result["new_plan"], [])
        self.assertIn("같은 수정안", result["message"])
        self.assertEqual(model.generate_content.call_count, 2)

    def test_missing_constraints_triggers_feedback_retry(self):
        good_plan = _with_zone(self.base, "A", day="목")
        result, model = _run(
            _final("proposal", "조건 누락", good_plan, constraints=None),
            _final("proposal", "조건 포함", good_plan, constraints={}),
        )
        self.assertEqual(result["status"], "proposal")
        feedback = model.generate_content.call_args_list[1].kwargs["contents"][-1].parts[0].text
        self.assertIn("constraints 필드 필요", feedback)

    def test_unchanged_plan_returns_keep_message_and_same_plan(self):
        reversed_plan = list(reversed(deepcopy(self.base)))
        result, _ = _run(
            _final("proposal", "기존 배정 유지", reversed_plan, constraints={})
        )
        self.assertEqual(result["status"], "proposal")
        self.assertEqual(agent._fingerprint(result["new_plan"]), agent._fingerprint(self.base))
        self.assertIn("변경 없음", result["message"])

    def test_weather_failure_does_not_get_stored_as_verified(self):
        thursday_plan = _with_zone(self.base, "A", day="목")
        result, _ = _run(
            _response(_call("get_weather", {"day": "목"}, "w1")),
            _final("proposal", "목요일 이동", thursday_plan, constraints={}),
        )
        self.assertEqual(result["status"], "proposal")
        self.assertIn("기상 예보 미확인", result["message"])

    def test_parse_constraints_rejects_bad_types(self):
        for bad in (None, [], {"unknown": []}, {"workers": "1팀"}, {"deadlines": [{"zone": "A"}]}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                agent._parse_constraints(bad)

    def test_unknown_zone_or_team_in_constraints_fails_validation(self):
        constraints = agent._parse_constraints({
            "workers": [{"team": "제1팀", "count": 2, "days": ["금"]}],
            "absent": [{"team": "제2팀", "days": ["금"]}],
            "deadlines": [{"zone": "A구역", "day": "금", "part": "오전"}],
            "equipment": [{"zone": "C구역", "item": "절단기"}],
        })
        problems, _ = agent._validate_plan(self.base, constraints, self.handlers, {}, self.base)
        self.assertTrue(any("제1팀" in p for p in problems), problems)
        self.assertTrue(any("제2팀" in p for p in problems), problems)
        self.assertTrue(any("A구역" in p for p in problems), problems)
        self.assertTrue(any("C구역" in p for p in problems), problems)

    def test_worker_count_cannot_inflate_beyond_team_baseline(self):
        inflated = agent._parse_constraints({
            "workers": [{"team": "2팀", "count": 5, "days": ["금"]}]
        })
        problems, _ = agent._validate_plan(self.base, inflated, self.handlers, {}, self.base)
        self.assertTrue(any("기준 인원" in p for p in problems), problems)

    def test_whitespace_in_plan_fields_is_normalized(self):
        spaced = [{"zone": " A ", "team": " 1팀 ", "day": " 목 ", "part": " 종일 "}] + deepcopy(self.base[1:])
        result, _ = _run(_final("proposal", "공백 포함", spaced, constraints={}))
        self.assertEqual(result["status"], "proposal")
        self.assertEqual(result["new_plan"][0]["zone"], "A")
        self.assertEqual(result["new_plan"][0]["team"], "1팀")
        self.assertEqual(result["new_plan"][0]["day"], "목")

    def test_distinct_failed_proposals_stop_at_max_final_retries(self):
        bad1 = _with_zone(self.base, "A", team="3팀")
        bad2 = _with_zone(self.base, "B", day="수")
        bad3 = _with_zone(self.base, "A", part="오전")
        bad4 = _with_zone(self.base, "C", team="2팀")
        result, model = _run(
            _final("proposal", "1차", bad1, {}),
            _final("proposal", "2차", bad2, {}),
            _final("proposal", "3차", bad3, {}),
            _final("proposal", "4차", bad4, {}),
        )
        self.assertEqual(result["status"], "handover")
        self.assertEqual(model.generate_content.call_count, agent.MAX_FINAL_RETRIES)
        self.assertIn("확정하지 못해", result["message"])

    def test_duplicate_zones_and_unknown_workers_caught_even_with_minimal_check_plan(self):
        minimal_handlers = _handlers()
        minimal_handlers["check_plan"] = lambda plan, workers=None: {"ok": True, "problems": []}
        empty = agent._parse_constraints({})

        dup4 = deepcopy(self.base) + [{"zone": "A", "team": "1팀", "day": "목", "part": "종일"}]
        dup_problems, _ = agent._validate_plan(dup4, empty, minimal_handlers, {}, self.base)
        self.assertTrue(any("중복" in p for p in dup_problems), dup_problems)

        missing_problems, _ = agent._validate_plan(self.base[:2], empty, minimal_handlers, {}, self.base)
        self.assertTrue(any("누락" in p for p in missing_problems), missing_problems)

        model = Mock()
        model.generate_content.side_effect = [
            _response(_call("check_plan", {"plan": dup4, "workers": {"없는팀": 2}}, "c1")),
            _final("handover", "보완 필요"),
        ]
        result = agent._run_agent(
            "중복 구역 확인", [], model=model,
            safety_fn=Mock(return_value=SAFE), tools=minimal_handlers,
        )
        tool_out = json.loads(
            next(x for x in result["tool_log"] if x["tool"] == "check_plan")["output"]
        )["result"]
        self.assertFalse(tool_out["ok"])
        self.assertTrue(any("중복" in p for p in tool_out["problems"]), tool_out)
        self.assertTrue(any("없는팀" in p for p in tool_out["problems"]), tool_out)


if __name__ == "__main__":
    unittest.main()
