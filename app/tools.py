"""LlamaIndex tool functions exposed to the single Sama FunctionAgent."""

from __future__ import annotations

import json
from typing import Callable

from app.curriculum import PHONEME_GUIDE, TRACKS, find_drill
from app.db import get_learner_progress, record_attempt


def build_agent_tools(db_path: str, active_model: str) -> list[Callable]:
    """Build bound tool callables scoped to the configured SQLite database."""

    def list_lesson_drills(track_id: str = "", level: str = "") -> str:
        """List available English speaking and accent reduction drills.

        Args:
            track_id: Optional track filter (minimal_pairs, vowel_clarity, word_stress, connected_speech, shadowing).
            level: Optional difficulty filter (beginner, intermediate, advanced).
        """
        results = []
        norm_track = track_id.strip().lower()
        norm_level = level.strip().lower()

        for track in TRACKS:
            if norm_track and track["id"] != norm_track:
                continue
            for drill in track["drills"]:
                if norm_level and drill["level"] != norm_level:
                    continue
                results.append(
                    {
                        "id": drill["id"],
                        "track": track["title"],
                        "level": drill["level"],
                        "title": drill["title"],
                        "target_text": drill["target_text"],
                        "stress_guide": drill["stress_guide"],
                        "ipa": drill["ipa"],
                        "focus_sounds": drill["focus_sounds"],
                    }
                )
        return json.dumps({"count": len(results), "drills": results}, ensure_ascii=False)

    def get_phoneme_coaching_guide(sound_or_symbol: str) -> str:
        """Look up mouth/tongue placement cues and minimal pairs for a target sound.

        Args:
            sound_or_symbol: IPA symbol or common label (e.g. '/θ/', 'th', '/p/', 'r', 'schwa').
        """
        query = sound_or_symbol.strip().lower()
        alias_map = {
            "th": "/θ/",
            "voiceless th": "/θ/",
            "voiced th": "/ð/",
            "p": "/p/",
            "b": "/b/",
            "v": "/v/",
            "f": "/f/",
            "r": "/r/",
            "l": "/l/",
            "ih": "/ɪ/",
            "short i": "/ɪ/",
            "ee": "/iː/",
            "long e": "/iː/",
            "schwa": "/ə/",
        }
        key = alias_map.get(query, sound_or_symbol.strip())
        guide = PHONEME_GUIDE.get(key)
        if not guide:
            return json.dumps(
                {
                    "found": False,
                    "message": f"No built-in card for '{sound_or_symbol}'. Use your phonetic expertise to explain placement, voicing, and 3 minimal pairs.",
                    "available_keys": list(PHONEME_GUIDE.keys()),
                },
                ensure_ascii=False,
            )
        return json.dumps({"found": True, "symbol": key, **guide}, ensure_ascii=False)

    def save_pronunciation_score(
        user_id: str,
        drill_id: str,
        target_text: str,
        heard_text: str,
        accuracy_score: int,
        fluency_score: int,
        prosody_score: int,
        problem_phonemes: list[str],
        coaching_tip: str,
    ) -> str:
        """Persist a speaking drill evaluation and update XP, daily streak, and hearts.

        Args:
            user_id: Unique learner identifier.
            drill_id: ID of the practiced drill (or 'free_practice').
            target_text: The phrase the learner attempted to say.
            heard_text: What the learner actually pronounced (transcribed).
            accuracy_score: Integer 0 to 100 for phoneme/word accuracy.
            fluency_score: Integer 0 to 100 for smoothness and pacing.
            prosody_score: Integer 0 to 100 for word stress, rhythm, and intonation.
            problem_phonemes: List of specific sounds needing work (e.g. ['/θ/', '/ɪ/']).
            coaching_tip: One concise, actionable tip for the next attempt.
        """
        result = record_attempt(
            db_path=db_path,
            user_id=user_id,
            drill_id=drill_id,
            target_text=target_text,
            heard_text=heard_text,
            accuracy_score=accuracy_score,
            fluency_score=fluency_score,
            prosody_score=prosody_score,
            problem_phonemes=problem_phonemes or [],
            coaching_tip=coaching_tip,
            model_used=active_model,
        )
        return json.dumps(result, ensure_ascii=False)

    def fetch_learner_progress(user_id: str) -> str:
        """Fetch a learner's XP, level, streak, hearts, mastered drills, and weak phonemes.

        Args:
            user_id: Unique learner identifier.
        """
        progress = get_learner_progress(db_path=db_path, user_id=user_id)
        return json.dumps(progress, ensure_ascii=False)

    def get_drill_details(drill_id: str) -> str:
        """Retrieve exact IPA, stress guide, and coaching cue for a specific drill ID.

        Args:
            drill_id: Drill identifier such as 'mp_th_1' or 'vc_iy_ih'.
        """
        drill = find_drill(drill_id.strip())
        if not drill:
            return json.dumps({"found": False, "drill_id": drill_id})
        return json.dumps({"found": True, **drill}, ensure_ascii=False)

    return [
        list_lesson_drills,
        get_phoneme_coaching_guide,
        get_drill_details,
        save_pronunciation_score,
        fetch_learner_progress,
    ]
