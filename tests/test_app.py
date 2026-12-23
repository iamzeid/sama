"""Unit tests for Sama Speaking Coach."""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path

from app.config import Settings
from app.curriculum import TRACKS, find_drill
from app.db import get_learner_progress, init_db, record_attempt, refill_hearts
from app.models_catalog import clear_model_cache, list_available_models
from app.tools import build_agent_tools


def test_default_model_is_gemini_helium() -> None:
    cfg = Settings(gemini_api_key="", google_api_key="")
    assert cfg.default_model == "gemini-helium"


def test_curriculum_lookup() -> None:
    assert len(TRACKS) >= 5
    drill = find_drill("mp_th_1")
    assert drill is not None
    assert "think" in drill["target_text"].lower()


def test_db_progress_xp_streak_hearts(tmp_path: Path) -> None:
    db_file = str(tmp_path / "test.db")
    init_db(db_file)

    # Passing high-accuracy attempt earns XP and starts streak
    res1 = record_attempt(
        db_path=db_file,
        user_id="u1",
        drill_id="mp_th_1",
        target_text="I think three things through carefully.",
        heard_text="I think three things through carefully.",
        accuracy_score=92,
        fluency_score=88,
        prosody_score=85,
        problem_phonemes=[],
        coaching_tip="Great crisp /θ/.",
        model_used="gemini-helium",
    )
    assert res1["xp_earned"] == 25
    assert res1["streak"] == 1
    assert res1["hearts"] == 5
    assert res1["heart_lost"] is False

    # Low-accuracy attempt below 60 deducts a heart and logs weak phoneme
    res2 = record_attempt(
        db_path=db_file,
        user_id="u1",
        drill_id="mp_pb_1",
        target_text="Please pack the big blue paper bag.",
        heard_text="Please back the big blue paper bag.",
        accuracy_score=50,
        fluency_score=65,
        prosody_score=60,
        problem_phonemes=["/p/"],
        coaching_tip="Add a stronger puff of air on /p/.",
        model_used="gemini-helium",
    )
    assert res2["hearts"] == 4
    assert res2["heart_lost"] is True

    progress = get_learner_progress(db_file, "u1")
    assert progress["total_attempts"] == 2
    assert "mp_th_1" in progress["mastered_drills"]
    assert progress["weak_phonemes"][0]["phoneme"] == "/p/"

    refilled = refill_hearts(db_file, "u1")
    assert refilled["hearts"] == 5


def test_agent_tools_json_outputs(tmp_path: Path) -> None:
    db_file = str(tmp_path / "tools.db")
    init_db(db_file)
    tools = {fn.__name__: fn for fn in build_agent_tools(db_file, "gemini-helium")}

    drills = json.loads(tools["list_lesson_drills"](track_id="minimal_pairs"))
    assert drills["count"] >= 4

    guide = json.loads(tools["get_phoneme_coaching_guide"]("th"))
    assert guide["found"] is True
    assert guide["symbol"] == "/θ/"

    saved = json.loads(
        tools["save_pronunciation_score"](
            user_id="u2",
            drill_id="vc_iy_ih",
            target_text="This big ship carries six green sheep.",
            heard_text="This big sheep carries six green sheep.",
            accuracy_score=74,
            fluency_score=80,
            prosody_score=78,
            problem_phonemes=["/ɪ/"],
            coaching_tip="Keep 'ship' shorter and more relaxed.",
        )
    )
    assert saved["xp_earned"] == 15

    prog = json.loads(tools["fetch_learner_progress"]("u2"))
    assert prog["xp"] == 15


def test_model_catalog_fallback_without_key() -> None:
    clear_model_cache()
    cfg = Settings(gemini_api_key="", google_api_key="")
    data = list_available_models(cfg, force_refresh=True)
    assert data["default_model"] == "gemini-helium"
    assert data["source"] == "fallback"
    assert data["models"][0]["id"] == "gemini-helium"
    assert data["models"][0]["is_default"] is True


def test_model_catalog_uses_official_sdk(monkeypatch) -> None:
    clear_model_cache()

    class FakeModel:
        def __init__(self, name: str, display_name: str, actions: list[str]) -> None:
            self.name = name
            self.display_name = display_name
            self.supported_actions = actions
            self.description = f"Desc for {name}"
            self.input_token_limit = 1048576
            self.output_token_limit = 65536

    class FakeModels:
        def list(self):
            return [
                FakeModel("models/gemini-helium", "Gemini Helium", ["generateContent"]),
                FakeModel("models/gemini-3.8-flash", "Gemini 3.8 Flash", ["generateContent"]),
                FakeModel("models/text-embedding-004", "Embedding", ["embedContent"]),
            ]

    class FakeClient:
        def __init__(self, api_key: str) -> None:
            assert api_key == "fake-key"
            self.models = FakeModels()

    fake_google = types.ModuleType("google")
    fake_genai = types.ModuleType("google.genai")
    fake_genai.Client = FakeClient
    fake_google.genai = fake_genai
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)

    cfg = Settings(gemini_api_key="fake-key", default_model="gemini-helium")
    data = list_available_models(cfg, force_refresh=True)
    ids = [m["id"] for m in data["models"]]
    assert data["source"] == "official_api"
    assert ids[0] == "gemini-helium"
    assert "gemini-3.8-flash" in ids
    assert "text-embedding-004" not in ids
