"""Unit tests for alignment, XP math, S2S live config, LLM retries/fallbacks, supervisor routing, and storage."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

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

from backend import llm, s2s, storage
from backend.agents.progress import update_progress_record
from backend.agents.pronunciation import align_words, pronunciation_coach_node
from backend.agents.supervisor import _compact_state_summary, supervisor_node
from backend.llm import (
    _build_compact_format_hint,
    _build_gemini_generate_config,
    _extract_json_object,
    _extract_message_text,
    get_provider_name,
)
from backend.state import RouteDecision
from backend.storage import default_progress


class TestLinguaSpeakLogic(unittest.TestCase):
    def tearDown(self) -> None:
        s2s._cached_working_target = None
        s2s._clear_failure_cooldowns()
        llm._cached_gemini_model = None
        llm._failed_gemini_models.clear()
        llm._gemini_clients.clear()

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
        self.assertEqual(s2s.get_s2s_model_chain()[0], "gemini-live-1")
        self.assertEqual(s2s._get_api_version_chain("gemini-3.8-live")[0], "v1beta")

    def test_s2s_build_live_config_model_specific_thinking(self) -> None:
        cfg_live1 = s2s.build_live_config("gemini-live-1", "sys", modality="AUDIO")
        self.assertEqual(cfg_live1["thinking_config"], {"thinking_level": "MINIMAL"})

        cfg_4 = s2s.build_live_config("gemini-4-live", "sys", modality="AUDIO")
        self.assertEqual(cfg_4["thinking_config"], {"thinking_level": "MINIMAL"})

        cfg_38 = s2s.build_live_config("gemini-3.8-live", "sys", modality="AUDIO")
        self.assertNotIn("thinking_config", cfg_38)

        cfg_ext = s2s.build_live_config("gemini-3.8-live-extended-thinking", "sys", modality="AUDIO")
        self.assertEqual(cfg_ext["thinking_config"], {"thinking_level": "LOW"})

        cfg_25 = s2s.build_live_config("gemini-2.5-flash-native-audio-preview-12-2025", "sys", modality="AUDIO")
        self.assertEqual(cfg_25["thinking_config"], {"thinking_budget": 0})

    def test_s2s_failure_cooldown_skips_bad_target(self) -> None:
        s2s._mark_target_failed("gemini-live-1", "v1beta")
        targets = s2s._build_candidate_targets()
        self.assertNotIn(("gemini-live-1", "v1beta"), targets)
        self.assertIn(("gemini-4-live", "v1beta"), targets)

    def test_gemini_generate_config_schema_and_thinking(self) -> None:
        cfg_35 = _build_gemini_generate_config("gemini-3.5-flash-lite", "sys", "router", 0.0, RouteDecision)
        self.assertEqual(cfg_35["thinking_config"], {"thinking_level": "MINIMAL"})
        self.assertNotIn("temperature", cfg_35)
        self.assertEqual(cfg_35["response_mime_type"], "application/json")
        self.assertIn("response_json_schema", cfg_35)
        self.assertGreaterEqual(cfg_35["max_output_tokens"], 256)

        cfg_38 = _build_gemini_generate_config("gemini-3.8-flash", "sys", "coach", 0.2, RouteDecision)
        self.assertEqual(cfg_38["thinking_config"], {"thinking_level": "LOW"})
        self.assertNotIn("temperature", cfg_38)

        cfg_25 = _build_gemini_generate_config("gemini-2.5-flash-lite", "sys", "chat", 0.5, None)
        self.assertEqual(cfg_25["thinking_config"], {"thinking_budget": 0})
        self.assertEqual(cfg_25["temperature"], 0.5)

    def test_invoke_gemini_rest_retries_and_falls_back(self) -> None:
        class _Resp:
            text = '{"next_agent": "FINISH", "reasoning": "Done."}'

        calls: list[str] = []

        def _fake_generate(model, contents, config):
            calls.append(model)
            if model == "gemini-3.5-flash-lite":
                raise RuntimeError("HTTP 404 model not found")
            if calls.count("gemini-3.6-flash") == 1:
                raise RuntimeError("HTTP 503 service unavailable")
            return _Resp()

        fake_client = types.SimpleNamespace(
            models=types.SimpleNamespace(generate_content=_fake_generate)
        )
        with (
            mock.patch.dict(os.environ, {"GOOGLE_API_KEY": "test-key"}, clear=False),
            mock.patch.object(llm, "_get_gemini_client", return_value=fake_client),
            mock.patch.object(llm.time, "sleep", return_value=None),
        ):
            parsed, model_used = llm._invoke_gemini_rest(
                system_prompt="sys",
                user_prompt="user",
                task="router",
                temperature=0.0,
                schema=RouteDecision,
            )

        self.assertEqual(parsed.next_agent, "FINISH")
        self.assertEqual(model_used, "gemini-3.6-flash")
        self.assertEqual(llm.get_gemini_text_model_chain()[0], "gemini-3.6-flash")
        self.assertIn("gemini-3.5-flash-lite", llm._failed_gemini_models)

    def test_invoke_gemini_rest_fails_fast_on_auth_error(self) -> None:
        calls: list[str] = []

        def _fake_generate(model, contents, config):
            calls.append(model)
            raise RuntimeError("401 API_KEY_INVALID: API key not valid")

        fake_client = types.SimpleNamespace(
            models=types.SimpleNamespace(generate_content=_fake_generate)
        )
        with (
            mock.patch.dict(os.environ, {"GOOGLE_API_KEY": "bad-key"}, clear=False),
            mock.patch.object(llm, "_get_gemini_client", return_value=fake_client),
        ):
            with self.assertRaises(RuntimeError) as ctx:
                llm._invoke_gemini_rest("sys", "user", "chat", 0.3, None)
        self.assertIn("authentication failed", str(ctx.exception).lower())
        self.assertEqual(len(calls), 1)

    def test_extract_message_text_handles_blocks(self) -> None:
        self.assertEqual(_extract_message_text("  hello  "), "hello")
        self.assertEqual(
            _extract_message_text([{"type": "text", "text": "Hello "}, {"type": "text", "text": "world"}]),
            "Hello world",
        )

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

    def test_supervisor_fast_path_skips_llm_for_explicit_intents(self) -> None:
        with mock.patch("backend.agents.supervisor.invoke_structured_fast") as mock_llm:
            step1 = supervisor_node({"intent": "speak_drill", "visited_agents": [], "is_last_exercise": False})
            self.assertEqual(step1["next_agent"], "pronunciation_coach")

            step2 = supervisor_node(
                {"intent": "speak_drill", "visited_agents": ["pronunciation_coach"], "is_last_exercise": False}
            )
            self.assertEqual(step2["next_agent"], "progress_tracker")

            step3 = supervisor_node(
                {
                    "intent": "speak_drill",
                    "visited_agents": ["pronunciation_coach", "progress_tracker"],
                    "is_last_exercise": False,
                }
            )
            self.assertEqual(step3["next_agent"], "FINISH")

            step3_last = supervisor_node(
                {
                    "intent": "speak_drill",
                    "visited_agents": ["pronunciation_coach", "progress_tracker"],
                    "is_last_exercise": True,
                }
            )
            self.assertEqual(step3_last["next_agent"], "curriculum_planner")
            mock_llm.assert_not_called()

    def test_supervisor_auto_intent_uses_live_llm(self) -> None:
        with mock.patch(
            "backend.agents.supervisor.invoke_structured_fast",
            return_value=(RouteDecision(next_agent="speaking_partner", reasoning="Chat."), "gemini-3.5-flash-lite"),
        ) as mock_llm:
            out = supervisor_node({"intent": "auto", "visited_agents": []})
        self.assertEqual(out["next_agent"], "speaking_partner")
        mock_llm.assert_called_once()

    def test_pronunciation_coach_uses_lesson_focus_sounds_fallback(self) -> None:
        fake_coaching = types.SimpleNamespace(coaching_tip="Nice work!", focus_sounds=[])
        with mock.patch(
            "backend.agents.pronunciation.invoke_structured_fast",
            return_value=(fake_coaching, "gemini-3.5-flash-lite"),
        ):
            out = pronunciation_coach_node(
                {
                    "lesson_id": "u1-l1",
                    "exercise_index": 0,
                    "user_transcript": "hello nice to meet you this morning",
                    "intent": "speak_drill",
                }
            )
        self.assertEqual(out["pronunciation_report"]["focus_sounds"], ["/θ/", "/ð/", "/ɪ/"])

    def test_storage_atomic_roundtrip_and_corrupt_recovery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "progress.json"
            with mock.patch.object(storage, "DATA_PATH", path):
                saved = default_progress()
                saved["xp"] = 123
                storage.save_progress(saved)
                self.assertEqual(storage.load_progress()["xp"], 123)

                path.write_text("{corrupt json", encoding="utf-8")
                self.assertEqual(storage.load_progress()["xp"], 0)

    def test_s2s_bridge_multiturn_and_clean_disconnect(self) -> None:
        sent_to_browser: list[dict] = []
        browser_msgs = [
            {"type": "websocket.receive", "text": json.dumps({"type": "text", "text": "Hi"})},
            {"type": "websocket.receive", "text": "{bad-json"},
            {"type": "websocket.receive", "text": json.dumps({"type": "end"})},
        ]

        class _FakeWS:
            async def send_json(self, payload):
                sent_to_browser.append(payload)

            async def receive(self):
                if browser_msgs:
                    msg = browser_msgs.pop(0)
                    if '"end"' in msg.get("text", ""):
                        await asyncio.sleep(0.02)
                    return msg
                await asyncio.sleep(0.05)
                return {"type": "websocket.disconnect"}

        turn_counter = {"n": 0}

        class _FakeSession:
            async def send_realtime_input(self, **kwargs):
                return None

            async def send_client_content(self, **kwargs):
                return None

            async def receive(self):
                turn_counter["n"] += 1
                if turn_counter["n"] == 1:
                    yield types.SimpleNamespace(
                        go_away=None,
                        server_content=types.SimpleNamespace(
                            interrupted=True,
                            model_turn=None,
                            input_transcription=None,
                            output_transcription=types.SimpleNamespace(text="Hello!"),
                            turn_complete=True,
                        ),
                    )
                elif turn_counter["n"] == 2:
                    yield types.SimpleNamespace(
                        go_away=None,
                        server_content=types.SimpleNamespace(
                            interrupted=False,
                            model_turn=None,
                            input_transcription=types.SimpleNamespace(text="Hi"),
                            output_transcription=types.SimpleNamespace(text="How are you?"),
                            turn_complete=True,
                        ),
                    )
                else:
                    return

        class _FakeConnCM:
            async def __aenter__(self):
                return _FakeSession()

            async def __aexit__(self, *args):
                return False

        fake_genai = types.ModuleType("google.genai")

        class _FakeClient:
            def __init__(self, **kwargs):
                self.aio = types.SimpleNamespace(
                    live=types.SimpleNamespace(connect=lambda **kw: _FakeConnCM())
                )

        fake_genai.Client = _FakeClient
        fake_google = types.ModuleType("google")
        fake_google.genai = fake_genai

        with (
            mock.patch.dict(os.environ, {"GOOGLE_API_KEY": "test-key"}, clear=False),
            mock.patch.dict(sys.modules, {"google": fake_google, "google.genai": fake_genai}),
        ):
            asyncio.run(s2s.run_s2s_bridge(_FakeWS(), mode="roleplay", target_phrase="", scenario="Cafe"))

        types_seen = [m["type"] for m in sent_to_browser]
        self.assertEqual(types_seen[0], "ready")
        self.assertIn("interrupted", types_seen)
        self.assertEqual(types_seen.count("turn_complete"), 2)
        self.assertEqual(s2s._cached_working_target, ("gemini-live-1", "v1beta"))
        self.assertNotIn("error", types_seen)

    def test_s2s_bridge_greeting_zero_pcm_and_in_progress_guard(self) -> None:
        sent_to_browser: list[dict] = []
        client_contents: list[dict] = []
        user_sent = asyncio.Event()
        browser_msgs = [
            {"type": "websocket.receive", "text": json.dumps({"type": "text", "text": "One latte please"})},
            {"type": "websocket.receive", "text": json.dumps({"type": "end"})},
        ]

        class _FakeWS:
            async def send_json(self, payload):
                sent_to_browser.append(payload)

            async def receive(self):
                if browser_msgs:
                    msg = browser_msgs.pop(0)
                    if '"end"' in msg.get("text", ""):
                        await asyncio.sleep(0.02)
                    else:
                        await asyncio.sleep(0.005)
                    return msg
                await asyncio.sleep(0.05)
                return {"type": "websocket.disconnect"}

        turn_counter = {"n": 0}

        class _FakeSession:
            async def send_realtime_input(self, **kwargs):
                return None

            async def send_client_content(self, **kwargs):
                client_contents.append(kwargs)
                if len(client_contents) >= 2:
                    user_sent.set()

            async def receive(self):
                turn_counter["n"] += 1
                if turn_counter["n"] == 1:
                    # Intermediate turn_complete with IN_PROGRESS + leading zero-PCM chunk.
                    yield types.SimpleNamespace(
                        go_away=None,
                        server_content=types.SimpleNamespace(
                            interrupted=False,
                            model_turn=types.SimpleNamespace(
                                parts=[
                                    types.SimpleNamespace(
                                        inline_data=types.SimpleNamespace(data=b"\x00\x00", mime_type="audio/pcm;rate=24000")
                                    ),
                                    types.SimpleNamespace(
                                        inline_data=types.SimpleNamespace(data=b"\x01\x02\x03\x04\x05\x06", mime_type="audio/pcm;rate=24000")
                                    ),
                                ]
                            ),
                            input_transcription=None,
                            output_transcription=types.SimpleNamespace(text="Hi! Welcome!"),
                            turn_complete=True,
                            interaction_status="IN_PROGRESS",
                        ),
                    )
                    yield types.SimpleNamespace(
                        go_away=None,
                        server_content=types.SimpleNamespace(
                            interrupted=False,
                            model_turn=None,
                            input_transcription=None,
                            output_transcription=None,
                            turn_complete=True,
                            interaction_status="IDLE",
                        ),
                    )
                elif turn_counter["n"] == 2:
                    await user_sent.wait()
                    yield types.SimpleNamespace(
                        go_away=None,
                        server_content=types.SimpleNamespace(
                            interrupted=False,
                            model_turn=None,
                            input_transcription=types.SimpleNamespace(text="One latte please"),
                            output_transcription=types.SimpleNamespace(text="Sure, coming right up!"),
                            turn_complete=True,
                            interaction_status="IDLE",
                        ),
                    )
                else:
                    return

        class _FakeConnCM:
            async def __aenter__(self):
                return _FakeSession()

            async def __aexit__(self, *args):
                return False

        fake_genai = types.ModuleType("google.genai")

        class _FakeClient:
            def __init__(self, **kwargs):
                self.aio = types.SimpleNamespace(
                    live=types.SimpleNamespace(connect=lambda **kw: _FakeConnCM())
                )

        fake_genai.Client = _FakeClient
        fake_google = types.ModuleType("google")
        fake_google.genai = fake_genai

        with (
            mock.patch.dict(os.environ, {"GOOGLE_API_KEY": "test-key"}, clear=False),
            mock.patch.dict(sys.modules, {"google": fake_google, "google.genai": fake_genai}),
        ):
            asyncio.run(
                s2s.run_s2s_bridge(
                    _FakeWS(),
                    mode="roleplay",
                    target_phrase="",
                    scenario="Cafe",
                    starter="Hi there! Welcome to Morning Cup.",
                )
            )

        types_seen = [m["type"] for m in sent_to_browser]
        self.assertEqual(types_seen[:2], ["ready", "greeting_start"])
        self.assertEqual(len(client_contents), 2)
        audio_msgs = [m for m in sent_to_browser if m["type"] == "audio"]
        self.assertEqual(len(audio_msgs), 1)
        turn_completes = [m for m in sent_to_browser if m["type"] == "turn_complete"]
        self.assertEqual(len(turn_completes), 2)
        self.assertTrue(turn_completes[0].get("is_greeting"))
        self.assertFalse(turn_completes[1].get("is_greeting", False))

    def test_roleplay_progress_marks_completed(self) -> None:
        updated, gained = update_progress_record(
            default_progress(),
            "u2-l1",
            accuracy_score=95,
            focus_sounds=["/æ/", "/r/"],
            xp_bonus=min(max(0, 60 - 1), 10) * 5,
        )
        self.assertIn("u2-l1", updated["completed_lessons"])
        self.assertEqual(gained, 80)


if __name__ == "__main__":
    unittest.main()
