"""SQLite persistence for learner profiles, streaks, XP, hearts, and drill history."""

from __future__ import annotations

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any

MAX_HEARTS = 5
XP_PER_LEVEL = 100


def _connect(db_path: str) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db(db_path: str) -> None:
    """Create tables if they do not already exist."""
    with _connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS learners (
                user_id TEXT PRIMARY KEY,
                display_name TEXT NOT NULL DEFAULT 'Learner',
                xp INTEGER NOT NULL DEFAULT 0,
                streak INTEGER NOT NULL DEFAULT 0,
                hearts INTEGER NOT NULL DEFAULT 5,
                last_practice_date TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                drill_id TEXT NOT NULL,
                target_text TEXT NOT NULL,
                heard_text TEXT NOT NULL DEFAULT '',
                accuracy_score INTEGER NOT NULL,
                fluency_score INTEGER NOT NULL,
                prosody_score INTEGER NOT NULL,
                problem_phonemes TEXT NOT NULL DEFAULT '[]',
                coaching_tip TEXT NOT NULL DEFAULT '',
                model_used TEXT NOT NULL DEFAULT '',
                xp_earned INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES learners(user_id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_attempts_user_created
                ON attempts(user_id, created_at DESC);
            """
        )


def ensure_learner(db_path: str, user_id: str) -> dict[str, Any]:
    """Fetch or create a learner row."""
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM learners WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO learners (user_id, hearts) VALUES (?, ?)",
                (user_id, MAX_HEARTS),
            )
            row = conn.execute(
                "SELECT * FROM learners WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        return dict(row)


def _compute_streak(last_date_str: str | None, current_streak: int) -> tuple[int, str]:
    today = date.today()
    today_str = today.isoformat()
    if last_date_str == today_str:
        return max(current_streak, 1), today_str
    yesterday_str = (today - timedelta(days=1)).isoformat()
    if last_date_str == yesterday_str:
        return current_streak + 1, today_str
    return 1, today_str


def record_attempt(
    db_path: str,
    user_id: str,
    drill_id: str,
    target_text: str,
    heard_text: str,
    accuracy_score: int,
    fluency_score: int,
    prosody_score: int,
    problem_phonemes: list[str],
    coaching_tip: str,
    model_used: str = "",
) -> dict[str, Any]:
    """Store a speaking attempt and update XP, daily streak, and hearts."""
    accuracy_score = max(0, min(100, int(accuracy_score)))
    fluency_score = max(0, min(100, int(fluency_score)))
    prosody_score = max(0, min(100, int(prosody_score)))

    # Award XP proportional to performance; deduct 1 heart if accuracy is below 60.
    if accuracy_score >= 85:
        xp_earned = 25
    elif accuracy_score >= 70:
        xp_earned = 15
    elif accuracy_score >= 60:
        xp_earned = 10
    else:
        xp_earned = 5

    heart_delta = -1 if accuracy_score < 60 else 0

    with _connect(db_path) as conn:
        learner = conn.execute(
            "SELECT * FROM learners WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if learner is None:
            conn.execute(
                "INSERT INTO learners (user_id, hearts) VALUES (?, ?)",
                (user_id, MAX_HEARTS),
            )
            learner = conn.execute(
                "SELECT * FROM learners WHERE user_id = ?",
                (user_id,),
            ).fetchone()

        new_streak, today_str = _compute_streak(
            learner["last_practice_date"], learner["streak"]
        )
        new_xp = learner["xp"] + xp_earned
        new_hearts = max(0, min(MAX_HEARTS, learner["hearts"] + heart_delta))

        conn.execute(
            """
            UPDATE learners
            SET xp = ?, streak = ?, hearts = ?, last_practice_date = ?
            WHERE user_id = ?
            """,
            (new_xp, new_streak, new_hearts, today_str, user_id),
        )

        cursor = conn.execute(
            """
            INSERT INTO attempts (
                user_id, drill_id, target_text, heard_text,
                accuracy_score, fluency_score, prosody_score,
                problem_phonemes, coaching_tip, model_used, xp_earned
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                drill_id,
                target_text,
                heard_text,
                accuracy_score,
                fluency_score,
                prosody_score,
                json.dumps(problem_phonemes),
                coaching_tip,
                model_used,
                xp_earned,
            ),
        )
        attempt_id = cursor.lastrowid

    return {
        "attempt_id": attempt_id,
        "xp_earned": xp_earned,
        "total_xp": new_xp,
        "level": (new_xp // XP_PER_LEVEL) + 1,
        "streak": new_streak,
        "hearts": new_hearts,
        "heart_lost": heart_delta < 0,
    }


def refill_hearts(db_path: str, user_id: str) -> dict[str, Any]:
    """Restore hearts back to full (5) after a practice review."""
    ensure_learner(db_path, user_id)
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE learners SET hearts = ? WHERE user_id = ?",
            (MAX_HEARTS, user_id),
        )
    return get_learner_progress(db_path, user_id)


def get_learner_progress(db_path: str, user_id: str) -> dict[str, Any]:
    """Return aggregated progress metrics, mastered drills, and weak phonemes."""
    learner = ensure_learner(db_path, user_id)
    with _connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT drill_id, target_text, accuracy_score, fluency_score, prosody_score,
                   problem_phonemes, coaching_tip, model_used, xp_earned, created_at
            FROM attempts
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT 50
            """,
            (user_id,),
        ).fetchall()

    total_attempts = len(rows)
    avg_accuracy = (
        round(sum(r["accuracy_score"] for r in rows) / total_attempts)
        if total_attempts
        else 0
    )
    mastered_drills = sorted(
        {r["drill_id"] for r in rows if r["accuracy_score"] >= 80}
    )

    phoneme_counts: dict[str, int] = {}
    recent_attempts: list[dict[str, Any]] = []
    for r in rows:
        phonemes = json.loads(r["problem_phonemes"] or "[]")
        for ph in phonemes:
            key = str(ph).strip()
            if key:
                phoneme_counts[key] = phoneme_counts.get(key, 0) + 1
        if len(recent_attempts) < 8:
            recent_attempts.append(
                {
                    "drill_id": r["drill_id"],
                    "target_text": r["target_text"],
                    "accuracy_score": r["accuracy_score"],
                    "fluency_score": r["fluency_score"],
                    "prosody_score": r["prosody_score"],
                    "problem_phonemes": phonemes,
                    "coaching_tip": r["coaching_tip"],
                    "xp_earned": r["xp_earned"],
                    "created_at": r["created_at"],
                }
            )

    weak_phonemes = [
        {"phoneme": k, "count": v}
        for k, v in sorted(phoneme_counts.items(), key=lambda x: (-x[1], x[0]))[:6]
    ]

    xp = learner["xp"]
    return {
        "user_id": user_id,
        "display_name": learner["display_name"],
        "xp": xp,
        "level": (xp // XP_PER_LEVEL) + 1,
        "xp_to_next_level": XP_PER_LEVEL - (xp % XP_PER_LEVEL),
        "streak": learner["streak"],
        "hearts": learner["hearts"],
        "max_hearts": MAX_HEARTS,
        "total_attempts": total_attempts,
        "avg_accuracy": avg_accuracy,
        "mastered_drills": mastered_drills,
        "weak_phonemes": weak_phonemes,
        "recent_attempts": recent_attempts,
    }
