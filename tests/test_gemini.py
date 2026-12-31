"""V0.2–0.3. Live calls require explicit opt-in. Never print credentials."""
import os
from pathlib import Path
import unittest
from unittest.mock import Mock

from dotenv import dotenv_values
from google import genai
from google.genai import types
from langgraph.graph import StateGraph
from langgraph.graph import START, END
from typing import TypedDict
import safety
from plan_tools import find_team

CONFIG = dotenv_values(Path(__file__).resolve().parents[1] / ".env")
LIVE = os.getenv("MARINE_LIVE_TESTS") == "1"
MODEL = os.getenv("GEMINI_MODEL") or CONFIG.get("GEMINI_MODEL") or safety.MODEL
KEY = os.getenv("GEMINI_API_KEY") or CONFIG.get("GEMINI_API_KEY")
QUERY = "금요일에 절단기를 쓸 수 있는 수거팀을 도구로 조회해 주세요."
DECL = types.FunctionDeclaration(name="find_team", description="장비와 요일에 맞는 수거팀 조회",
    parameters_json_schema={"type": "object", "properties": {
        "equipment": {"type": "string"}, "day": {"type": "string", "enum": ["수","목","금"]}},
        "required": ["equipment","day"]})


class Probe(TypedDict):
    query: str
    teams: list


def probe(model):
    # YARU examples/tool_calls.py chatbot -> tools, adapted for google-genai.
    def chatbot(state):
        response = model.generate_content(model=MODEL, contents=state["query"],
            config=types.GenerateContentConfig(tools=[types.Tool(function_declarations=[DECL])],
                automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True)))
        calls = response.function_calls or []
        if len(calls) != 1 or calls[0].name != "find_team":
            raise ValueError("팀 조회 호출이 없습니다.")
        return {"teams": find_team(**calls[0].args)}
    builder = StateGraph(Probe)
    builder.add_node("chatbot", chatbot)
    builder.add_edge(START, "chatbot")
    builder.add_edge("chatbot", END)
    return builder.compile().invoke({"query": QUERY})["teams"]


class GeminiProbe(unittest.TestCase):
    def test_offline_sdk_graph_to_real_tool(self):
        model = Mock()
        model.generate_content.return_value.function_calls = [
            types.FunctionCall(name="find_team", args={"equipment":"절단기", "day":"금"})]
        self.assertEqual([t["team"] for t in probe(model)], ["3팀"])

    def test_reject_unknown_tool(self):
        model = Mock()
        model.generate_content.return_value.function_calls = [
            types.FunctionCall(name="apply_plan", args={})]
        with self.assertRaises(ValueError):
            probe(model)

    @unittest.skipUnless(LIVE and KEY, "MARINE_LIVE_TESTS=1 및 Gemini 키 필요")
    def test_live_01_response(self):
        with genai.Client(api_key=KEY, http_options=types.HttpOptions(timeout=30000)) as client:
            self.assertTrue(client.models.generate_content(model=MODEL, contents="연결 확인이라고 답하세요.").text.strip())

    @unittest.skipUnless(LIVE and KEY, "MARINE_LIVE_TESTS=1 및 Gemini 키 필요")
    def test_live_02_function_call(self):
        with genai.Client(api_key=KEY, http_options=types.HttpOptions(timeout=30000)) as client:
            self.assertEqual([t["team"] for t in probe(client.models)], ["3팀"])
