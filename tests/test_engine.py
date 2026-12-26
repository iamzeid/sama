"""Unit and integration tests for LinguaSpeak's decentralized LangGraph Swarm."""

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

from langchain_core.messages import HumanMessage
from langgraph.graph import END
from langgraph.types import Command

from backend import curriculum, llm, main, s2s, storage
from backend.agents.curriculum_agent import LessonRecommendation
from backend.agents.handoff import (
    SWARM_REGISTRY,
    build_handoff_command,
    get_swarm_topology,
    maybe_auto_handoff,
)
from backend.agents.progress import update_progress_record
from backend.agents.pronunciation import CoachingOutput, align_words, pronunciation_coach_node
from backend.graph import build_tutor_graph, route_to_active_agent
from backend.llm import (
    _build_compact_format_hint,
    _build_gemini_generate_config,
    _extract_json_object,
    _extract_message_text,
    get_provider_name,
)
from backend.state import HandoffDecision
from backend.storage import default_progress


class TestLinguaSpeakSwarm(unittest.TestCase):
    def tearDown(self) -> None:
        s2s._cached_working_target = None
        s2s._clear_failure_cooldowns()
        llm._cached_gemini_model = None
        llm._failed_gemini_models.clear()
        llm._gemini_clients.clear()

    def test_swarm_topology_has_no_supervisor(self) -> None:
        graph = build_tutor_graph()
        nodes = set(graph.get_graph().nodes.keys())
        self.assertNotIn("supervisor", nodes)
        for name in SWARM_REGISTRY:
            self.assertIn(name, nodes)

        topo = get_swarm_topology()
        self.assertEqual(topo["pattern"], "decentralized_peer_handoff")
        self.assertFalse(topo["supervisor_node"])
        self.assertEqual(set(topo["agents"].keys()), set(SWARM_REGISTRY.keys()))

    def test_entry_router_explicit_and_sticky_active_agent(self) -> None:
        self.assertEqual(route_to_active_agent({"intent": "speak_drill"}), "pronunciation_coach")
        self.assertEqual(route_to_active_agent({"intent": "explain"}), "pronunciation_coach")
        self.assertEqual(route_to_active_agent({"intent": "roleplay"}), "speaking_partner")
        self.assertEqual(route_to_active_agent({"intent": "next_lesson"}), "curriculum_planner")
        self.assertEqual(route_to_active_agent({"intent": "status"}), "progress_tracker")

        # Sticky active_agent takes priority on auto turns.
        self.assertEqual(
            route_to_active_agent({"intent": "auto", "active_agent": "speaking_partner", "lesson_id": "u1-l1"}),
            "speaking_partner",
        )
        self.assertEqual(
            route_to_active_agent({"intent": "auto", "active_agent": "curriculum_planner", "lesson_id": "u1-l1"}),
            "curriculum_planner",
        )
        # Without sticky active_agent, auto falls back to lesson mode.
        self.assertEqual(
            route_to_active_agent({"intent": "auto", "lesson_id": "u2-l1"}),
            "speaking_partner",
        )
        self.assertEqual(
            route_to_active_agent({"intent": "auto", "lesson_id": "u1-l1"}),
            "pronunciation_coach",
        )

    def test_build_handoff_command_guards_cycles_and_step_cap(self) -> None:
        cmd_ok = build_handoff_command(
            state={"visited_agents": [], "step_count": 1, "max_steps": 8, "handoff_history": []},
            from_agent="pronunciation_coach",
            target_agent="progress_tracker",
            reason="Save score.",
            persist_active_agent="pronunciation_coach",
        )
        self.assertIsInstance(cmd_ok, Command)
        self.assertEqual(cmd_ok.goto, "progress_tracker")
        self.assertEqual(cmd_ok.update["active_agent"], "pronunciation_coach")
        self.assertEqual(cmd_ok.update["handoff_history"][-1]["to_agent"], "progress_tracker")

        # Cycle back to already-visited peer terminates cleanly.
        cmd_cycle = build_handoff_command(
            state={"visited_agents": ["speaking_partner"], "step_count": 2, "max_steps": 8},
            from_agent="pronunciation_coach",
            target_agent="speaking_partner",
            reason="Loop attempt.",
        )
        self.assertEqual(cmd_cycle.goto, END)
        self.assertEqual(cmd_cycle.update["handoff_history"][-1]["mode"], "guard")

        # Step cap terminates cleanly.
        cmd_cap = build_handoff_command(
            state={"visited_agents": [], "step_count": 8, "max_steps": 8},
            from_agent="pronunciation_coach",
            target_agent="progress_tracker",
            reason="Too deep.",
        )
        self.assertEqual(cmd_cap.goto, END)
        self.assertEqual(cmd_cap.update["handoff_history"][-1]["mode"], "guard")

        # Self/disallowed target terminates cleanly.
        cmd_self = build_handoff_command(
            state={"visited_agents": [], "step_count": 1, "max_steps": 8},
            from_agent="pronunciation_coach",
            target_agent="pronunciation_coach",
            reason="Invalid self edge.",
        )
        self.assertEqual(cmd_self.goto, END)
        self.assertEqual(cmd_self.update["handoff_history"][-1]["mode"], "guard")

    def test_maybe_auto_handoff_paths(self) -> None:
        # Keep ownership -> returns None.
        with mock.patch(
            "backend.agents.handoff.invoke_structured_fast",
            return_value=(HandoffDecision(target_agent="speaking_partner", reason="Keep chatting."), "mock"),
        ):
            out = maybe_auto_handoff(
                state={"intent": "auto", "auto_handoff_pending": True, "visited_agents": []},
                current_agent="speaking_partner",
            )
        self.assertIsNone(out)

        # Peer handoff -> returns Command(goto=peer).
        with mock.patch(
            "backend.agents.handoff.invoke_structured_fast",
            return_value=(HandoffDecision(target_agent="pronunciation_coach", reason="User asked about phonics."), "mock"),
        ):
            cmd = maybe_auto_handoff(
                state={"intent": "auto", "auto_handoff_pending": True, "visited_agents": []},
                current_agent="speaking_partner",
            )
        self.assertEqual(cmd.goto, "pronunciation_coach")
        self.assertEqual(cmd.update["active_agent"], "pronunciation_coach")
        self.assertFalse(cmd.update["auto_handoff_pending"])

        # FINISH -> returns Command(goto=END).
        with mock.patch(
            "backend.agents.handoff.invoke_structured_fast",
            return_value=(HandoffDecision(target_agent="FINISH", reason="Nothing else needed."), "mock"),
        ):
            cmd_end = maybe_auto_handoff(
                state={"intent": "auto", "auto_handoff_pending": True, "visited_agents": []},
                current_agent="speaking_partner",
            )
        self.assertEqual(cmd_end.goto, END)

    def test_swarm_end_to_end_speak_drill_mid_and_last_exercise(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "progress.json"
            graph = build_tutor_graph()
            fake_tip = CoachingOutput(coaching_tip="Great clarity!", focus_sounds=["/θ/"])
            fake_rec = LessonRecommendation(lesson_id="u1-l2", reason="Practice minimal pairs next.")
            with (
                mock.patch.object(storage, "DATA_PATH", path),
                mock.patch(
                    "backend.agents.pronunciation.invoke_structured_fast",
                    return_value=(fake_tip, "mock"),
                ),
                mock.patch(
                    "backend.agents.curriculum_agent.invoke_structured_fast",
                    return_value=(fake_rec, "mock"),
                ) as mock_planner,
            ):
                # Mid-lesson drill: pronunciation_coach -> progress_tracker -> END
                mid_res = graph.invoke(
                    {
                        "messages": [HumanMessage(content="Hello, nice to meet you this morning")],
                        "intent": "speak_drill",
                        "lesson_id": "u1-l1",
                        "exercise_index": 0,
                        "is_last_exercise": False,
                        "target_phrase": "Hello, nice to meet you this morning",
                        "user_transcript": "Hello, nice to meet you this morning",
                        "auto_handoff_pending": False,
                        "handoff_history": [],
                        "visited_agents": [],
                        "step_count": 0,
                        "max_steps": 8,
                        "trace": [],
                        "final_response": "",
                        "pronunciation_report": None,
                        "conversation_reply": "",
                        "recommended_lesson_id": "",
                    },
                    config={"configurable": {"thread_id": "t-drill-mid"}},
                )
                self.assertEqual(mid_res["visited_agents"], ["pronunciation_coach", "progress_tracker"])
                self.assertEqual(mid_res["active_agent"], "pronunciation_coach")
                self.assertEqual(mid_res["last_xp_gained"], 20)
                self.assertEqual(mid_res["final_response"], "Great clarity!")
                mock_planner.assert_not_called()

                # Last exercise: pronunciation_coach -> progress_tracker -> curriculum_planner -> END
                last_res = graph.invoke(
                    {
                        "messages": [HumanMessage(content="Could you please repeat that slowly")],
                        "intent": "speak_drill",
                        "lesson_id": "u1-l1",
                        "exercise_index": 2,
                        "is_last_exercise": True,
                        "target_phrase": "Could you please repeat that slowly",
                        "user_transcript": "Could you please repeat that slowly",
                        "auto_handoff_pending": False,
                        "handoff_history": [],
                        "visited_agents": [],
                        "step_count": 0,
                        "max_steps": 8,
                        "trace": [],
                        "final_response": "",
                        "pronunciation_report": None,
                        "conversation_reply": "",
                        "recommended_lesson_id": "",
                    },
                    config={"configurable": {"thread_id": "t-drill-last"}},
                )
                self.assertEqual(
                    last_res["visited_agents"],
                    ["pronunciation_coach", "progress_tracker", "curriculum_planner"],
                )
                self.assertEqual(last_res["recommended_lesson_id"], "u1-l2")
                self.assertEqual(last_res["active_agent"], "curriculum_planner")
                self.assertEqual(last_res["final_response"], "Great clarity!")
                mock_planner.assert_called_once()

    def test_swarm_end_to_end_explain_next_lesson_status_and_roleplay(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "progress.json"
            graph = build_tutor_graph()
            fake_tip = CoachingOutput(coaching_tip="Put your tongue between your teeth.", focus_sounds=["/θ/"])
            fake_rec = LessonRecommendation(lesson_id="u2-l1", reason="Try cafe roleplay.")
            with (
                mock.patch.object(storage, "DATA_PATH", path),
                mock.patch("backend.agents.pronunciation.invoke_structured_fast", return_value=(fake_tip, "mock")),
                mock.patch("backend.agents.conversation.invoke_text_fast", return_value=("Sure! Iced or hot?", "mock")),
                mock.patch("backend.agents.curriculum_agent.invoke_structured_fast", return_value=(fake_rec, "mock")),
            ):
                # Explain: single peer hop, no XP change.
                exp = graph.invoke(
                    {
                        "messages": [HumanMessage(content="sank you")],
                        "intent": "explain",
                        "lesson_id": "u1-l1",
                        "exercise_index": 1,
                        "target_phrase": "Thank you so much for your help",
                        "user_transcript": "sank you",
                        "progress_snapshot": default_progress(),
                        "auto_handoff_pending": False,
                        "handoff_history": [],
                        "visited_agents": [],
                        "step_count": 0,
                        "max_steps": 8,
                        "trace": [],
                        "final_response": "",
                        "pronunciation_report": None,
                        "conversation_reply": "",
                        "recommended_lesson_id": "",
                    },
                    config={"configurable": {"thread_id": "t-explain"}},
                )
                self.assertEqual(exp["visited_agents"], ["pronunciation_coach"])
                self.assertEqual(exp["active_agent"], "pronunciation_coach")
                self.assertEqual(exp["progress_snapshot"]["xp"], 0)
                self.assertFalse(path.exists())

                # Roleplay: speaking_partner -> progress_tracker -> END; keeps speaking_partner sticky.
                rp = graph.invoke(
                    {
                        "messages": [HumanMessage(content="One oat latte please")],
                        "intent": "roleplay",
                        "lesson_id": "u2-l1",
                        "exercise_index": 0,
                        "is_last_exercise": True,
                        "user_transcript": "One oat latte please",
                        "progress_snapshot": default_progress(),
                        "auto_handoff_pending": False,
                        "handoff_history": [],
                        "visited_agents": [],
                        "step_count": 0,
                        "max_steps": 8,
                        "trace": [],
                        "final_response": "",
                        "pronunciation_report": None,
                        "conversation_reply": "",
                        "recommended_lesson_id": "",
                    },
                    config={"configurable": {"thread_id": "t-roleplay"}},
                )
                self.assertEqual(rp["visited_agents"], ["speaking_partner", "progress_tracker"])
                self.assertEqual(rp["active_agent"], "speaking_partner")
                self.assertEqual(rp["conversation_reply"], "Sure! Iced or hot?")
                self.assertEqual(rp["progress_snapshot"]["xp"], 10)
                self.assertFalse(path.exists())

                # Status: progress_tracker -> END without mutating XP.
                st = graph.invoke(
                    {
                        "messages": [HumanMessage(content="status")],
                        "intent": "status",
                        "lesson_id": "u2-l1",
                        "progress_snapshot": rp["progress_snapshot"],
                        "auto_handoff_pending": False,
                        "handoff_history": [],
                        "visited_agents": [],
                        "step_count": 0,
                        "max_steps": 8,
                        "trace": [],
                        "final_response": "",
                        "pronunciation_report": None,
                        "conversation_reply": "",
                        "recommended_lesson_id": "",
                    },
                    config={"configurable": {"thread_id": "t-status"}},
                )
                self.assertEqual(st["visited_agents"], ["progress_tracker"])
                self.assertIn("10 XP", st["final_response"])
                self.assertEqual(st["progress_snapshot"]["xp"], 10)
                self.assertFalse(path.exists())

                # Next lesson: single peer hop.
                nl = graph.invoke(
                    {
                        "messages": [HumanMessage(content="next_lesson")],
                        "intent": "next_lesson",
                        "lesson_id": "u1-l1",
                        "progress_snapshot": rp["progress_snapshot"],
                        "auto_handoff_pending": False,
                        "handoff_history": [],
                        "visited_agents": [],
                        "step_count": 0,
                        "max_steps": 8,
                        "trace": [],
                        "final_response": "",
                        "pronunciation_report": None,
                        "conversation_reply": "",
                        "recommended_lesson_id": "",
                    },
                    config={"configurable": {"thread_id": "t-next"}},
                )
                self.assertEqual(nl["visited_agents"], ["curriculum_planner"])
                self.assertEqual(nl["recommended_lesson_id"], "u2-l1")
                self.assertEqual(nl["active_agent"], "curriculum_planner")

    def test_swarm_sticky_auto_handoff_across_turns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "progress.json"
            graph = build_tutor_graph()
            cfg = {"configurable": {"thread_id": "t-sticky-swarm"}}
            fake_tip = CoachingOutput(coaching_tip="Buzz the 'th' gently.", focus_sounds=["/θ/"])

            with (
                mock.patch.object(storage, "DATA_PATH", path),
                mock.patch("backend.agents.conversation.invoke_text_fast", return_value=("Welcome! What drink?", "mock")),
                mock.patch("backend.agents.pronunciation.invoke_structured_fast", return_value=(fake_tip, "mock")),
            ):
                # Turn 1: explicit roleplay sets sticky active_agent = speaking_partner.
                t1 = graph.invoke(
                    {
                        "messages": [HumanMessage(content="Hi barista!")],
                        "intent": "roleplay",
                        "lesson_id": "u2-l1",
                        "user_transcript": "Hi barista!",
                        "auto_handoff_pending": False,
                        "handoff_history": [],
                        "visited_agents": [],
                        "step_count": 0,
                        "max_steps": 8,
                        "trace": [],
                        "final_response": "",
                        "pronunciation_report": None,
                        "conversation_reply": "",
                        "recommended_lesson_id": "",
                    },
                    config=cfg,
                )
                self.assertEqual(t1["active_agent"], "speaking_partner")

                # Turn 2: intent="auto" resumes at speaking_partner; LLM hands off to pronunciation_coach.
                with mock.patch(
                    "backend.agents.handoff.invoke_structured_fast",
                    return_value=(HandoffDecision(target_agent="pronunciation_coach", reason="Pronunciation request."), "mock"),
                ) as mock_handoff:
                    t2 = graph.invoke(
                        {
                            "messages": [HumanMessage(content="thank you")],
                            "intent": "auto",
                            "lesson_id": "u1-l1",
                            "target_phrase": "Thank you",
                            "user_transcript": "thank you",
                            "auto_handoff_pending": True,
                            "handoff_history": [],
                            "visited_agents": [],
                            "step_count": 0,
                            "max_steps": 8,
                            "trace": [],
                            "final_response": "",
                            "pronunciation_report": None,
                            "conversation_reply": "",
                            "recommended_lesson_id": "",
                        },
                        config=cfg,
                    )
                self.assertEqual(t2["visited_agents"], ["speaking_partner", "pronunciation_coach", "progress_tracker"])
                self.assertEqual(t2["active_agent"], "pronunciation_coach")
                self.assertEqual(t2["handoff_history"][0]["from_agent"], "speaking_partner")
                self.assertEqual(t2["handoff_history"][0]["to_agent"], "pronunciation_coach")
                mock_handoff.assert_called_once()

                # Turn 3: intent="auto" resumes DIRECTLY at sticky pronunciation_coach (keeps ownership).
                with mock.patch(
                    "backend.agents.handoff.invoke_structured_fast",
                    return_value=(HandoffDecision(target_agent="pronunciation_coach", reason="Stay on drill."), "mock"),
                ) as mock_handoff_3:
                    t3 = graph.invoke(
                        {
                            "messages": [HumanMessage(content="Thank you so much for your help")],
                            "intent": "auto",
                            "lesson_id": "u1-l1",
                            "target_phrase": "Thank you so much for your help",
                            "user_transcript": "Thank you so much for your help",
                            "auto_handoff_pending": True,
                            "handoff_history": [],
                            "visited_agents": [],
                            "step_count": 0,
                            "max_steps": 8,
                            "trace": [],
                            "final_response": "",
                            "pronunciation_report": None,
                            "conversation_reply": "",
                            "recommended_lesson_id": "",
                        },
                        config=cfg,
                    )
                self.assertEqual(t3["visited_agents"], ["pronunciation_coach", "progress_tracker"])
                self.assertEqual(t3["active_agent"], "pronunciation_coach")
                mock_handoff_3.assert_called_once()

    def test_client_owned_progress_and_curriculum_expansion(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "progress.json"
            with mock.patch.object(storage, "DATA_PATH", path):
                st = main.get_state()
                self.assertEqual(st["storage_mode"], "local")
                self.assertEqual(st["progress"]["xp"], 0)
                self.assertFalse(path.exists())

                client_progress = default_progress()
                client_progress["xp"] = 50
                done = main.complete_s2s_lesson(
                    main.S2sCompleteRequest(lesson_id="u2-l3", turns=2, progress=client_progress)
                )
                self.assertTrue(done["lesson_completed"])
                self.assertIn("u2-l3", done["progress"]["completed_lessons"])
                self.assertGreater(done["progress"]["xp"], 50)
                self.assertFalse(path.exists())

        clean = storage.normalize_progress({"xp": -5, "hearts": 999, "completed_lessons": ["u1-l1", 123]})
        self.assertEqual(clean["xp"], 0)
        self.assertEqual(clean["hearts"], clean["max_hearts"])
        self.assertEqual(clean["completed_lessons"], ["u1-l1"])

        lessons = curriculum.iter_lessons()
        ids = [l["id"] for l in lessons]
        self.assertGreaterEqual(len(curriculum.UNITS), 4)
        self.assertGreaterEqual(len(lessons), 14)
        self.assertEqual(len(ids), len(set(ids)))
        for lesson in lessons:
            self.assertIn(lesson["mode"], ("pronunciation", "roleplay"))
            self.assertGreaterEqual(len(lesson.get("exercises", [])), 1)
            if lesson["mode"] == "roleplay":
                self.assertTrue(lesson.get("scenario"))
                self.assertTrue(lesson.get("starter"))

    def test_health_and_turn_api_expose_swarm_metadata(self) -> None:
        health = main.health()
        self.assertEqual(health["architecture"], "swarm")
        self.assertIn("swarm", health)
        self.assertFalse(health["swarm"]["supervisor_node"])

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "progress.json"
            fake_tip = CoachingOutput(coaching_tip="Nice!", focus_sounds=["/θ/"])
            with (
                mock.patch.object(storage, "DATA_PATH", path),
                mock.patch("backend.agents.pronunciation.invoke_structured_fast", return_value=(fake_tip, "mock")),
            ):
                resp = main.run_turn(
                    main.TurnRequest(
                        intent="speak_drill",
                        lesson_id="u1-l1",
                        exercise_index=0,
                        user_transcript="Hello, nice to meet you this morning",
                        thread_id="api-swarm-test",
                    )
                )
        self.assertEqual(resp["active_agent"], "pronunciation_coach")
        self.assertGreaterEqual(len(resp["handoff_history"]), 2)
        self.assertEqual(resp["handoff_history"][0]["from_agent"], "pronunciation_coach")
        self.assertEqual(resp["handoff_history"][0]["to_agent"], "progress_tracker")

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
        echoed_only = '{"properties": {"target_agent": {"type": "string"}}, "title": "HandoffDecision"}'
        with self.assertRaises(ValueError):
            _extract_json_object(echoed_only, required_keys={"target_agent", "reason"})

        mixed = echoed_only + '\n{"target_agent": "pronunciation_coach", "reason": "Score speech."}'
        parsed = _extract_json_object(mixed, required_keys={"target_agent", "reason"})
        self.assertEqual(parsed["target_agent"], "pronunciation_coach")

    def test_compact_format_hint_has_no_schema_metadata(self) -> None:
        hint = _build_compact_format_hint(HandoffDecision)
        self.assertNotIn('"properties"', hint)
        self.assertIn('"target_agent"', hint)
        self.assertIn('"reason"', hint)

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
        cfg_35 = _build_gemini_generate_config("gemini-3.5-flash-lite", "sys", "router", 0.0, HandoffDecision)
        self.assertEqual(cfg_35["thinking_config"], {"thinking_level": "MINIMAL"})
        self.assertNotIn("temperature", cfg_35)
        self.assertEqual(cfg_35["response_mime_type"], "application/json")
        self.assertIn("response_json_schema", cfg_35)
        self.assertGreaterEqual(cfg_35["max_output_tokens"], 256)

        cfg_38 = _build_gemini_generate_config("gemini-3.8-flash", "sys", "coach", 0.2, HandoffDecision)
        self.assertEqual(cfg_38["thinking_config"], {"thinking_level": "LOW"})
        self.assertNotIn("temperature", cfg_38)

        cfg_25 = _build_gemini_generate_config("gemini-2.5-flash-lite", "sys", "chat", 0.5, None)
        self.assertEqual(cfg_25["thinking_config"], {"thinking_budget": 0})
        self.assertEqual(cfg_25["temperature"], 0.5)

    def test_invoke_gemini_rest_retries_and_falls_back(self) -> None:
        class _Resp:
            text = '{"target_agent": "FINISH", "reason": "Done."}'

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
                schema=HandoffDecision,
            )

        self.assertEqual(parsed.target_agent, "FINISH")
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

    def test_pronunciation_coach_uses_lesson_focus_sounds_fallback(self) -> None:
        fake_coaching = types.SimpleNamespace(coaching_tip="Nice work!", focus_sounds=[])
        with mock.patch(
            "backend.agents.pronunciation.invoke_structured_fast",
            return_value=(fake_coaching, "gemini-3.5-flash-lite"),
        ):
            cmd = pronunciation_coach_node(
                {
                    "lesson_id": "u1-l1",
                    "exercise_index": 0,
                    "user_transcript": "hello nice to meet you this morning",
                    "intent": "speak_drill",
                }
            )
        self.assertEqual(cmd.goto, "progress_tracker")
        self.assertEqual(cmd.update["pronunciation_report"]["focus_sounds"], ["/θ/", "/ð/", "/ɪ/"])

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


if __name__ == "__main__":
    unittest.main()
