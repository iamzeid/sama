"""Unit tests for alignment, XP math, S2S live config, echoed-schema guard, and no-demo checks."""

from __future__ import annotations

import os
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

if "langchain_core.messages" not in sys.modules:
    lc_mod = types.ModuleType("langchain_core")
    msg_mod = types.ModuleType("langchain_core.messages")

    class _BaseMsg:
        def __init__(self, content="", name=None):
            self.content = content
            self.name = name
            self.type = "ai"

    msg_mod.BaseMessage = _BaseMsg
    msg_mod.AIMessage = _BaseMsg
    msg_mod.HumanMessage = _BaseMsg
    msg_mod.SystemMessage = _BaseMsg
    sys.modules["langchain_core"] = lc_mod
    sys.modules["langchain_core.messages"] = msg_mod

if "langgraph.graph.message" not in sys.modules:
    lg_mod = types.ModuleType("langgraph")
    lg_graph = types.ModuleType("langgraph.graph")
    lg_msg = types.ModuleType("langgraph.graph.message")
    lg_msg.add_messages = lambda a, b: a + b
    sys.modules["langgraph"] = lg_mod
    sys.modules["langgraph.graph"] = lg_graph
    sys.modules["langgraph.graph.message"] = lg_msg

from backend import s2s
from backend.agents.progress import update_progress_record
from backend.agents.pronunciation import align_words
from backend.agents.supervisor import _compact_state_summary
from backend.llm import _build_compact_format_hint, _extract_json_object, get_provider_name
from backend.state import RouteDecision
from backend.storage import default_progress


class TestLinguaSpeakLogic(unittest.TestCase):
    def tearDown(self) -> None:
        s2s._cached_working_target = None

    def test_align_words_exact_scores_100(self) -> None:
        report = align_words("Thank you so much for your help", "thank you so much for your help!")
        self.assertEqual(report["accuracy_score"], 100)
        self.assertTrue(all(w["status"] == "correct" for w in report["words"]))

    def test_align_words_detects_mismatch(self) -> None:
        report = align_words("Thank you so much", "sank you so much")
        self.assertLess(report["accuracy_score"], 100)
        self.assertIn(report["words"][0]["status"], ("close", "missed"))

    def test_no_demo_mode_raises_without_key(self) -> None:
        old = {k: os.environ.pop(k, None) for k in ("LLM_PROVIDER", "GOOGLE_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY")}
        try:
            with self.assertRaises(RuntimeError):
                get_provider_name()
        finally:
            for k, v in old.items():
                if v is not None:
                    os.environ[k] = v

    def test_extract_json_object_skips_echoed_schema(self) -> None:
        echoed_only = '{"properties": {"next_agent": {"type": "string"}}, "title": "RouteDecision"}'
        with self.assertRaises(ValueError):
            _extract_json_object(echoed_only, required_keys={"next_agent", "reasoning"})

        mixed = echoed_only + '\n{"next_agent": "pronunciation_coach", "reasoning": "Score speech."}'
        parsed = _extract_json_object(mixed, required_keys={"next_agent", "reasoning"})
        self.assertEqual(parsed["next_agent"], "pronunciation_coach")

    def test_compact_format_hint_has_no_schema_metadata(self) -> None:
        hint = _build_compact_format_hint(RouteDecision)
        self.assertNotIn('"properties"', hint)
        self.assertIn('"next_agent"', hint)
        self.assertIn('"reasoning"', hint)

    def test_s2s_model_and_api_version_caching(self) -> None:
        s2s._remember_working_model("gemini-3.8-live", "v1alpha")
        self.assertEqual(s2s.get_s2s_model_chain()[0], "gemini-3.8-live")
        self.assertEqual(s2s._get_api_version_chain("gemini-3.8-live")[0], "v1alpha")
        s2s._forget_cached_model("gemini-3.8-live", "v1alpha")
        self.assertEqual(s2s.get_s2s_model_chain()[0], "gemini-4-live")
        self.assertEqual(s2s._get_api_version_chain("gemini-3.8-live")[0], "v1beta")

    def test_progress_pass_and_low_score(self) -> None:
        updated, gained = update_progress_record(default_progress(), "u1-l1", 92, ["/θ/"])
        self.assertEqual(gained, 20)
        self.assertIn("u1-l1", updated["completed_lessons"])

        updated_low, gained_low = update_progress_record(default_progress(), "u1-l1", 40, ["/θ/"])
        self.assertEqual(gained_low, 5)
        self.assertEqual(updated_low["hearts"], 4)

    def test_supervisor_compact_summary_includes_last_exercise(self) -> None:
        summary = _compact_state_summary(
            {
                "intent": "speak_drill",
                "lesson_id": "u1-l1",
                "is_last_exercise": True,
                "user_transcript": "hello",
                "visited_agents": ["pronunciation_coach"],
                "pronunciation_report": {"accuracy_score": 88},
            }
        )
        self.assertIn("is_last_exercise=True", summary)
        self.assertIn("last_score=88", summary)


if __name__ == "__main__":
    unittest.main()
