"""V0.6: 외부 도구 통합 오프라인 검증.

실제 rag.search_guideline/load_chunks, safety.CHECK_FAILED, weather.get_weather와
agent 그래프를 연결하되 외부 API(Gemini, KMA) 호출만 Mock/환경변수로 차단한다.
"""
import csv
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from google.genai import types
import agent
import plan_tools
import rag
import safety
import weather

ROOT = Path(__file__).resolve().parents[1]
SAFE = {"danger": False, "reason": "위험 보고 없음"}


def _base_plan():
    with (ROOT / "data" / "plan.csv").open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _response(*parts):
    return types.GenerateContentResponse(candidates=[
        types.Candidate(content=types.Content(role="model", parts=list(parts)))
    ])


def _call(name, args, call_id=None):
    return types.Part(function_call=types.FunctionCall(name=name, args=args, id=call_id))


def _final(status="handover", message="완료", plan=None, constraints=None):
    payload = {"status": status, "message": message, "new_plan": plan or []}
    if constraints is not None:
        payload["constraints"] = constraints
    return _response(types.Part(text=json.dumps(payload, ensure_ascii=False)))


class IntegrationTests(unittest.TestCase):
    def _handlers(self):
        return {
            "search_guideline": rag.search_guideline,
            "find_team": plan_tools.find_team,
            "check_plan": plan_tools.check_plan,
            "get_weather": weather.get_weather,
        }

    def test_real_rag_preserves_verbatim_chunk_as_evidence(self):
        chunk = rag.load_chunks()[0]
        model = Mock()
        model.generate_content.side_effect = [
            _response(_call("search_guideline", {"question": "폐그물 안전"}, "r1")),
            _final("handover", "근거 확인 완료"),
        ]
        with patch.object(rag, "rank", return_value=[(0.9, chunk)]):
            result = agent._run_agent(
                "폐그물 확인", [], model=model, safety_fn=Mock(return_value=SAFE),
                tools=self._handlers(),
            )
        self.assertEqual(result["evidence"], [chunk])

    def test_rag_service_error_is_distinguished_from_empty_result(self):
        model = Mock()
        model.generate_content.side_effect = [
            _response(_call("search_guideline", {"question": "폐그물"}, "r1")),
            _final("handover", "확인 불가"),
        ]
        with patch.object(rag, "rank", side_effect=TimeoutError), redirect_stdout(io.StringIO()):
            result = agent._run_agent(
                "폐그물 확인", [], model=model, safety_fn=Mock(return_value=SAFE),
                tools=self._handlers(),
            )
        self.assertEqual(result["evidence"], [])
        search_log = next(x for x in result["tool_log"] if x["tool"] == "search_guideline")
        self.assertIn("error", json.loads(search_log["output"])["result"])
        self.assertIn("서비스 오류", result["message"])

    def test_rag_empty_result_reports_no_match(self):
        model = Mock()
        model.generate_content.side_effect = [
            _response(_call("search_guideline", {"question": "무관 질문"}, "r1")),
            _final("handover", "확인 완료"),
        ]
        with patch.object(rag, "rank", return_value=[]):
            result = agent._run_agent(
                "무관 확인", [], model=model, safety_fn=Mock(return_value=SAFE),
                tools=self._handlers(),
            )
        self.assertEqual(result["evidence"], [])
        self.assertIn("근거를 찾지 못했습니다", result["message"])

    def test_safety_outage_prefix_differs_from_real_danger(self):
        outage = agent._run_agent(
            "현장 확인", [], model=Mock(),
            safety_fn=Mock(return_value={"danger": True, "reason": safety.CHECK_FAILED}),
        )
        real_danger = agent._run_agent(
            "현장 확인", [], model=Mock(),
            safety_fn=Mock(return_value={"danger": True, "reason": "정체를 모르는 용기"}),
        )
        self.assertEqual(outage["status"], "stop_work")
        self.assertEqual(real_danger["status"], "stop_work")
        self.assertIn(safety.CHECK_FAILED, outage["message"])
        self.assertIn("예방 차원", outage["message"])
        self.assertIn("위험 신호 감지", real_danger["message"])
        self.assertNotIn("예방 차원", real_danger["message"])

    def test_check_failed_constant_matches_safety_module(self):
        self.assertEqual(agent.CHECK_FAILED, safety.CHECK_FAILED)

    def test_weather_failure_warns_when_zone_moves_day(self):
        moved = deepcopy(_base_plan())
        next(row for row in moved if row["zone"] == "A")["day"] = "목"
        model = Mock()
        model.generate_content.side_effect = [
            _response(_call("get_weather", {"day": "목"}, "w1")),
            _final("proposal", "목요일 이동", moved, constraints={}),
        ]
        with patch.dict(weather.os.environ, {"KMA_API_KEY": "", "KMA_NX": "", "KMA_NY": ""}), \
                patch.object(weather, "urlopen") as urlopen:
            result = agent._run_agent(
                "일정 조정", [], model=model, safety_fn=Mock(return_value=SAFE),
                tools=self._handlers(),
            )
            urlopen.assert_not_called()
        self.assertEqual(result["status"], "proposal")
        self.assertIn("기상 예보 미확인", result["message"])

    def test_real_weather_not_configured_returns_ok_false_without_http(self):
        with patch.dict(weather.os.environ, {"KMA_API_KEY": "", "KMA_NX": "", "KMA_NY": ""}), \
                patch.object(weather, "urlopen") as urlopen:
            res = weather.get_weather("목")
            urlopen.assert_not_called()
        self.assertEqual(res, {"ok": False, "day": "목", "wind_ms": None, "rain_prob": None})

    def test_rag_corrupt_cache_recomputes_safely(self):
        import tempfile
        chunk = rag.load_chunks()[0]
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_file = Path(tmpdir) / "embeddings.json"
            for bad_json in ("null", "[]"):
                cache_file.write_text(bad_json, encoding="utf-8")
                with patch.object(rag, "CACHE_FILE", cache_file), \
                        patch.object(rag, "embed", return_value=[[0.1, 0.2]]) as mock_embed:
                    vecs = rag.embed_chunks([chunk])
                mock_embed.assert_called_once()
                self.assertEqual(vecs, [[0.1, 0.2]])


if __name__ == "__main__":
    unittest.main()
