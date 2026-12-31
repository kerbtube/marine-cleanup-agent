"""V0.7: 사건 메타데이터, 도구 예산 누적, 조건 이어받기, 후보 무효화 오프라인 검증."""
from copy import deepcopy
import csv
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch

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


def _call(name, args, call_id=None):
    return types.Part(function_call=types.FunctionCall(name=name, args=args, id=call_id))


def _final(status="handover", message="안내", plan=None, constraints=None):
    payload = {"status": status, "message": message, "new_plan": plan or []}
    if constraints is not None:
        payload["constraints"] = constraints
    return _response(types.Part(text=json.dumps(payload, ensure_ascii=False)))


def _handlers():
    return {
        "find_team": find_team,
        "check_plan": check_plan,
        "search_guideline": lambda question: {"found": False, "results": []},
        "get_weather": lambda day: {"ok": False, "day": day, "wind_ms": None, "rain_prob": None},
    }


def _run(message, history, *responses, safety=SAFE):
    model = Mock()
    model.generate_content.side_effect = list(responses)
    result = agent._run_agent(
        message,
        history,
        model=model,
        safety_fn=Mock(return_value=safety),
        tools=_handlers(),
    )
    return result, model


class HistoryStateTests(unittest.TestCase):
    def setUp(self):
        agent._PROPOSALS.clear()
        self.base = _base_plan()

    def tearDown(self):
        agent._PROPOSALS.clear()

    def test_followup_keeps_incident_id_and_budget_and_resets_for_new_incident(self):
        first, _ = _run(
            "장비 팀 확인", [],
            _response(_call("find_team", {"equipment": "절단기", "day": "금"}, "c1")),
            _final("need_info", "결원 인원이 몇 명인가요?"),
        )
        meta1 = first["history"][-1][agent.HISTORY_KEY]
        self.assertEqual(meta1["selected_calls"], 2)  # find_team + ask_field
        inc1 = meta1["incident_id"]
        self.assertTrue(inc1)

        second, model2 = _run(
            "1팀 1명 결원", first["history"],
            _response(_call("find_team", {"day": "목"}, "c2")),
            _final("handover", "인계"),
        )
        meta2 = second["history"][-1][agent.HISTORY_KEY]
        self.assertEqual(meta2["incident_id"], inc1)
        self.assertEqual(meta2["selected_calls"], 3)
        ctx = json.loads(model2.generate_content.call_args_list[0].kwargs["contents"][0].parts[0].text)
        self.assertEqual(ctx["selected_calls_used"], 2)

        fresh, _ = _run("새 사건", [], _final("handover", "종료"))
        meta_fresh = fresh["history"][-1][agent.HISTORY_KEY]
        self.assertNotEqual(meta_fresh["incident_id"], inc1)
        self.assertEqual(meta_fresh["selected_calls"], 0)

    def test_followup_danger_invalidates_only_same_incident_proposal(self):
        plan_a = _with_zone(self.base, "A", day="목")
        plan_b = _with_zone(self.base, "B", day="목")
        res_a, _ = _run("사건A", [], _final("proposal", "A 목요일", plan_a, {}))
        res_b, _ = _run("사건B", [], _final("proposal", "B 목요일", plan_b, {}))
        fp_a = agent._fingerprint(plan_a)
        fp_b = agent._fingerprint(plan_b)
        self.assertIn(fp_a, agent._PROPOSALS)
        self.assertIn(fp_b, agent._PROPOSALS)

        follow, _ = _run(
            "이상한 통에서 냄새가 심해요", res_a["history"],
            safety={"danger": True, "reason": "정체를 모르는 용기"},
        )
        self.assertEqual(follow["status"], "stop_work")
        self.assertNotIn(fp_a, agent._PROPOSALS)
        self.assertIn(fp_b, agent._PROPOSALS)

    def test_previous_constraints_forwarded_to_next_turn_context(self):
        swapped = _with_zone(_with_zone(self.base, "A", team="3팀"), "C", team="1팀")
        constraints = {
            "workers": [{"team": "1팀", "count": 3, "days": ["금"]}],
            "equipment": [{"zone": "A", "item": "절단기"}],
        }
        first, _ = _run("폐그물+결원", [], _final("proposal", "교환안", swapped, constraints))
        _, model2 = _run("조금 더 확인해 주세요", first["history"], _final("handover", "재검토 인계"))
        ctx = json.loads(model2.generate_content.call_args_list[0].kwargs["contents"][0].parts[0].text)
        self.assertEqual(ctx["previous_constraints"], agent._parse_constraints(constraints))

    def test_new_proposal_in_same_incident_replaces_old_and_keeps_other_incident(self):
        plan_1 = _with_zone(self.base, "A", day="목")
        plan_2 = _with_zone(self.base, "A", day="수")
        plan_other = _with_zone(self.base, "B", day="목")

        res_1, _ = _run("사건1", [], _final("proposal", "목요일", plan_1, {}))
        res_other, _ = _run("사건2", [], _final("proposal", "B 목요일", plan_other, {}))
        res_2, _ = _run("수요일로 바꿔줘", res_1["history"], _final("proposal", "수요일", plan_2, {}))

        self.assertEqual(res_2["status"], "proposal")
        self.assertNotIn(agent._fingerprint(plan_1), agent._PROPOSALS)
        self.assertIn(agent._fingerprint(plan_2), agent._PROPOSALS)
        self.assertIn(agent._fingerprint(plan_other), agent._PROPOSALS)

    def test_followup_need_info_invalidates_previous_proposal(self):
        plan_1 = _with_zone(self.base, "A", day="목")
        res_1, _ = _run("사건1", [], _final("proposal", "목요일", plan_1, {}))
        self.assertIn(agent._fingerprint(plan_1), agent._PROPOSALS)

        res_2, _ = _run("수정 요청", res_1["history"], _final("need_info", "원하는 요일은?"))
        self.assertEqual(res_2["status"], "need_info")
        self.assertNotIn(agent._fingerprint(plan_1), agent._PROPOSALS)

    def test_legacy_history_without_incident_id_is_rejected(self):
        history = [
            {"role": "user", "content": "이전"},
            {"role": "assistant", "content": "답", agent.HISTORY_KEY: {"selected_calls": 1}},
        ]
        res, model = _run("추가", history, _final("handover", "인계"))
        self.assertEqual(res["status"], "handover")
        model.generate_content.assert_not_called()

    def test_streamlit_session_isolates_approval(self):
        tmpdir = Path(tempfile.mkdtemp(prefix="marine_session_"))
        tmp_plan = tmpdir / "plan.csv"
        shutil.copy2(ROOT / "data" / "plan.csv", tmp_plan)
        try:
            plan_a = _with_zone(self.base, "A", day="목")
            with patch.object(agent, "PLAN_PATH", tmp_plan):
                with patch("agent._current_session_id", return_value="session-a"):
                    res = _run("A 목요일", [], _final("proposal", "A 목요일", plan_a, {}))[0]
                    self.assertEqual(res["status"], "proposal")
                with patch("agent._current_session_id", return_value="session-b"):
                    blocked = agent.apply_plan(plan_a)
                    self.assertFalse(blocked["ok"])
                with patch("agent._current_session_id", return_value="session-a"):
                    ok = agent.apply_plan(plan_a)
                    self.assertTrue(ok["ok"], ok)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    def test_new_request_in_same_session_invalidates_only_that_session(self):
        plan_a = _with_zone(self.base, "A", day="목")
        plan_b = _with_zone(self.base, "B", day="목")
        key_a = agent._proposal_key(agent._fingerprint(plan_a), "session-a")
        key_b = agent._proposal_key(agent._fingerprint(plan_b), "session-b")

        with patch("agent._current_session_id", return_value="session-a"):
            _run("사건A", [], _final("proposal", "A 목요일", plan_a, {}))
        with patch("agent._current_session_id", return_value="session-b"):
            _run("사건B", [], _final("proposal", "B 목요일", plan_b, {}))
        self.assertIn(key_a, agent._PROPOSALS)
        self.assertIn(key_b, agent._PROPOSALS)

        with patch("agent._current_session_id", return_value="session-a"):
            res = _run(
                "이상한 통에서 냄새가 심해요", [],
                safety={"danger": True, "reason": "정체를 모르는 용기"},
            )[0]
            self.assertEqual(res["status"], "stop_work")
        self.assertNotIn(key_a, agent._PROPOSALS)
        self.assertIn(key_b, agent._PROPOSALS)

    def test_weather_from_first_turn_persists_into_followup_validation(self):
        windy_handlers = _handlers()
        windy_handlers["get_weather"] = lambda day: {
            "ok": True, "day": day, "wind_ms": 12.0 if day == "목" else 3.0, "rain_prob": 10,
        }
        model1 = Mock()
        model1.generate_content.side_effect = [
            _response(_call("get_weather", {"day": "목"}, "w1")),
            _final("need_info", "어느 구역을 옮길까요?"),
        ]
        first = agent._run_agent(
            "목요일 날씨 먼저 봐주세요", [], model=model1,
            safety_fn=Mock(return_value=SAFE), tools=windy_handlers,
        )
        self.assertEqual(first["status"], "need_info")

        plan_a_thu = _with_zone(self.base, "A", day="목")
        model2 = Mock()
        model2.generate_content.side_effect = [
            _final("proposal", "A구역 목요일 이동", plan_a_thu, {}),
            _final("handover", "강풍으로 이동 불가하여 인계"),
        ]
        second = agent._run_agent(
            "A구역을 옮겨 주세요", first["history"], model=model2,
            safety_fn=Mock(return_value=SAFE), tools=_handlers(),
        )
        self.assertEqual(second["status"], "handover")
        feedback = model2.generate_content.call_args_list[1].kwargs["contents"][-1].parts[0].text
        self.assertIn("12.0", feedback)
        self.assertIn("순간풍속 아님", feedback)


if __name__ == "__main__":
    unittest.main()
