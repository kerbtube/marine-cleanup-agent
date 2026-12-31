"""V0.8: 검증 후보 원자적 저장(apply_plan) 보안·안정성 오프라인 테스트.

실제 data/plan.csv 대신 임시 폴더 복사본을 사용하고 agent.PLAN_PATH를 패치한다.
"""
from copy import deepcopy
import csv
import hashlib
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
REAL_PLAN = ROOT / "data" / "plan.csv"
SAFE = {"danger": False, "reason": "위험 보고 없음"}


def _response(*parts):
    return types.GenerateContentResponse(candidates=[
        types.Candidate(content=types.Content(role="model", parts=list(parts)))
    ])


def _final(status, message, plan, constraints):
    return _response(types.Part(text=json.dumps({
        "status": status, "message": message, "new_plan": plan, "constraints": constraints,
    }, ensure_ascii=False)))


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ApprovalStorageTests(unittest.TestCase):
    def setUp(self):
        self.real_hash_before = _sha256(REAL_PLAN)
        self.tmpdir = Path(tempfile.mkdtemp(prefix="marine_approval_"))
        self.tmp_plan = self.tmpdir / "plan.csv"
        shutil.copy2(REAL_PLAN, self.tmp_plan)
        agent._PROPOSALS.clear()
        with self.tmp_plan.open(encoding="utf-8-sig", newline="") as f:
            self.base = list(csv.DictReader(f))
        self.swapped = deepcopy(self.base)
        for row in self.swapped:
            if row["zone"] == "A":
                row["team"] = "3팀"
            elif row["zone"] == "C":
                row["team"] = "1팀"
        self.constraints = {
            "workers": [{"team": "1팀", "count": 3, "days": ["금"]}],
            "equipment": [{"zone": "A", "item": "절단기"}],
        }
        self.handlers = {
            "find_team": find_team,
            "check_plan": check_plan,
            "search_guideline": lambda question: {"found": False, "results": []},
            "get_weather": lambda day: {"ok": False, "day": day, "wind_ms": None, "rain_prob": None},
        }
        self.plan_patch = patch.object(agent, "PLAN_PATH", self.tmp_plan)
        self.plan_patch.start()

    def tearDown(self):
        self.plan_patch.stop()
        agent._PROPOSALS.clear()
        shutil.rmtree(self.tmpdir, ignore_errors=True)
        self.assertEqual(_sha256(REAL_PLAN), self.real_hash_before, "실제 data/plan.csv가 변경되면 안 됨")

    def _propose(self, plan=None, constraints=None):
        plan = self.swapped if plan is None else plan
        constraints = self.constraints if constraints is None else constraints
        model = Mock()
        model.generate_content.side_effect = [_final("proposal", "수정안", plan, constraints)]
        res = agent._run_agent(
            "폐그물 결원", [], model=model,
            safety_fn=Mock(return_value=SAFE), tools=self.handlers,
        )
        self.assertEqual(res["status"], "proposal")
        return res

    def test_unregistered_plan_refused_and_file_unchanged(self):
        before = _sha256(self.tmp_plan)
        res = agent.apply_plan(self.swapped)
        self.assertFalse(res["ok"])
        self.assertEqual(_sha256(self.tmp_plan), before)

    def test_valid_approval_writes_atomically_and_clears_registry(self):
        self._propose()
        res = agent.apply_plan(self.swapped)
        self.assertTrue(res["ok"], res)
        with self.tmp_plan.open(encoding="utf-8-sig", newline="") as f:
            saved = list(csv.DictReader(f))
        self.assertEqual(agent._fingerprint(saved), agent._fingerprint(self.swapped))
        self.assertEqual(agent._PROPOSALS, {})

    def test_double_approval_is_refused(self):
        self._propose()
        self.assertTrue(agent.apply_plan(self.swapped)["ok"])
        second = agent.apply_plan(self.swapped)
        self.assertFalse(second["ok"])

    def test_stale_base_plan_is_refused(self):
        self._propose()
        altered = deepcopy(self.base)
        altered[0]["day"] = "목"
        with self.tmp_plan.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=agent.PLAN_KEYS)
            writer.writeheader()
            writer.writerows(altered)
        before = _sha256(self.tmp_plan)
        res = agent.apply_plan(self.swapped)
        self.assertFalse(res["ok"])
        self.assertIn("변경", res["message"])
        self.assertEqual(_sha256(self.tmp_plan), before)

    def test_expired_proposal_is_refused(self):
        with patch.object(agent.time, "time", return_value=1000.0):
            self._propose()
        before = _sha256(self.tmp_plan)
        with patch.object(agent.time, "time", return_value=1000.0 + agent.PROPOSAL_TTL_SECONDS + 1):
            res = agent.apply_plan(self.swapped)
        self.assertFalse(res["ok"])
        self.assertIn("만료", res["message"])
        self.assertEqual(_sha256(self.tmp_plan), before)

    def test_unchanged_plan_cannot_be_applied(self):
        self._propose(plan=self.base, constraints={})
        before = _sha256(self.tmp_plan)
        res = agent.apply_plan(self.base)
        self.assertFalse(res["ok"])
        self.assertEqual(_sha256(self.tmp_plan), before)

    def test_revalidation_failure_blocks_save(self):
        self._propose()
        fp = agent._fingerprint(self.swapped)
        # 등록 후 인원 조건이 더 악화된 상황을 모사해 재검증 차단을 확인
        agent._PROPOSALS[fp]["constraints"]["workers"] = [{"team": "1팀", "count": 1, "days": ["금"]}]
        before = _sha256(self.tmp_plan)
        res = agent.apply_plan(self.swapped)
        self.assertFalse(res["ok"])
        self.assertIn("재검증", res["message"])
        self.assertEqual(_sha256(self.tmp_plan), before)

    def test_atomic_replace_failure_preserves_original_and_cleans_tmp(self):
        self._propose()
        before = _sha256(self.tmp_plan)
        with patch.object(agent.os, "replace", side_effect=OSError("disk full")):
            res = agent.apply_plan(self.swapped)
        self.assertFalse(res["ok"])
        self.assertEqual(_sha256(self.tmp_plan), before)
        self.assertEqual(list(self.tmpdir.glob("*.tmp")), [])

    def test_atomic_replace_retries_transient_permission_error(self):
        import os
        self._propose()
        real_replace = os.replace
        calls = {"n": 0}

        def flaky(src, dst):
            calls["n"] += 1
            if calls["n"] == 1:
                raise PermissionError("temporary lock")
            return real_replace(src, dst)

        with patch.object(agent.os, "replace", side_effect=flaky), \
                patch.object(agent.time, "sleep"):
            res = agent.apply_plan(self.swapped)
        self.assertTrue(res["ok"], res)
        self.assertEqual(calls["n"], 2)


if __name__ == "__main__":
    unittest.main()
