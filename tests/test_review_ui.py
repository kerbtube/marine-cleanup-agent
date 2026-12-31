"""V0.8. Run in the Streamlit environment. Never invoke the real agent."""
import csv
from importlib.machinery import ModuleSpec
from importlib.util import find_spec
from pathlib import Path
import sys
from types import ModuleType
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(find_spec("streamlit"), "Streamlit 환경에서 별도 실행")
class ReviewUI(unittest.TestCase):
    def setUp(self):
        from streamlit.testing.v1 import AppTest
        with (ROOT/"data/plan.csv").open(encoding="utf-8-sig", newline="") as fp:
            self.plan = list(csv.DictReader(fp))
        self.agent = ModuleType("agent")
        self.agent.__spec__ = ModuleSpec("agent", loader=None)
        self.agent.apply_plan = Mock(return_value=False)
        if "agent" in sys.modules:
            self.addCleanup(sys.modules.__setitem__, "agent", sys.modules["agent"])
        else:
            self.addCleanup(sys.modules.pop, "agent", None)
        sys.modules["agent"] = self.agent
        self.at = AppTest.from_file(str(ROOT/"app.py"), default_timeout=10)

    def submit(self, plan):
        self.agent.run_agent = Mock(return_value=dict(status="proposal", message="검토 완료",
            new_plan=plan, history=[], evidence=[], tool_log=[]))
        self.at.run()
        self.at.text_area[0].input("기존 배정을 확인해 주세요.")
        self.click("수정안 요청")
        self.agent.run_agent.assert_called_once()
        self.agent.apply_plan.assert_not_called()

    def click(self, label):
        next(b for b in self.at.button if b.label == label).click().run()
        self.assertFalse(self.at.exception)

    def can_approve(self):
        return any(b.label == "승인" and not b.disabled for b in self.at.button)

    def changed(self):
        return [dict(r, day="목" if r["day"] != "목" else "금") for r in self.plan]

    def test_changed_plan_can_be_reviewed(self):
        self.submit(self.changed())
        self.assertTrue(self.can_approve())

    def test_e05_unchanged_plan_has_no_approval_action(self):
        self.submit(self.plan[::-1])
        self.assertFalse(self.can_approve(), "같은 배정을 재저장할 필요가 없음")

    def test_no_approval_during_revision(self):
        self.submit(self.changed())
        self.click("수정 요청")
        self.assertFalse(self.can_approve(), "수정 요청 후 이전 안이 승인 가능한 상태")

    def test_failed_new_request_invalidates_old_proposal(self):
        self.submit(self.changed())
        self.agent.run_agent.side_effect = TimeoutError
        self.at.text_area[0].input("다른 요청입니다.")
        self.click("수정안 요청")
        self.assertFalse(self.can_approve(), "새 요청 실패 후 이전 안이 승인 가능한 상태")

    def test_reject_hides_approval_and_skips_apply(self):
        self.submit(self.changed())
        self.click("반려")
        self.assertFalse(self.can_approve())
        self.agent.apply_plan.assert_not_called()

    def test_reset_clears_result(self):
        self.submit(self.changed())
        self.click("새 요청으로 초기화")
        self.assertIsNone(self.at.session_state["result"])
        self.assertFalse(self.can_approve())

    def test_apply_plan_failure_message_shown_and_approval_hidden(self):
        self.agent.apply_plan = Mock(return_value={"ok": False, "message": "X"})
        self.submit(self.changed())
        self.click("승인")
        self.assertTrue(any("X" in err.value for err in self.at.error))
        self.assertFalse(self.can_approve())

    def test_cancel_revision_restores_approval_button(self):
        self.submit(self.changed())
        self.click("수정 요청")
        self.assertFalse(self.can_approve())
        self.click("수정 요청 취소")
        self.assertTrue(self.can_approve())
