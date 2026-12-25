"""Duolingo-style English pronunciation and speaking curriculum."""

from __future__ import annotations

from typing import Any

UNITS: list[dict[str, Any]] = [
    {
        "id": "unit-1",
        "title": "Unit 1 · Everyday Sounds",
        "description": "Clear vowel contrast, polite greetings, and natural word stress.",
        "color": "#58cc02",
        "lessons": [
            {
                "id": "u1-l1",
                "title": "Polite Greetings",
                "mode": "pronunciation",
                "difficulty": 1,
                "xp_reward": 20,
                "icon": "👋",
                "focus_sounds": ["/θ/", "/ð/", "/ɪ/"],
                "exercises": [
                    {
                        "prompt": "Say this warm greeting clearly:",
                        "target": "Hello, nice to meet you this morning",
                        "ipa": "/həˈloʊ naɪs tuː miːt juː ðɪs ˈmɔːrnɪŋ/",
                        "stress": "hel-LO, NICE to MEET you this MORN-ing",
                        "tip": "Place your tongue lightly between your teeth for the 'th' in 'this'.",
                    },
                    {
                        "prompt": "Focus on the soft 'th' sound:",
                        "target": "Thank you so much for your help",
                        "ipa": "/θæŋk juː soʊ mʌtʃ fɔːr jɔːr hɛlp/",
                        "stress": "THANK you so MUCH for your HELP",
                        "tip": "Push air softly past your tongue tip for 'Thank', without using your voice.",
                    },
                    {
                        "prompt": "Practice clear ending consonants:",
                        "target": "Could you please repeat that slowly",
                        "ipa": "/kʊd juː pliːz rɪˈpiːt ðæt ˈsloʊli/",
                        "stress": "Could you PLEASE re-PEAT that SLOW-ly",
                        "tip": "Release the 't' in 'repeat' and keep the 'o' in 'slowly' gliding smoothly.",
                    },
                ],
            },
            {
                "id": "u1-l2",
                "title": "Minimal Pairs Lab",
                "mode": "pronunciation",
                "difficulty": 1,
                "xp_reward": 25,
                "icon": "🎯",
                "focus_sounds": ["/p/", "/b/", "/iː/", "/ɪ/"],
                "exercises": [
                    {
                        "prompt": "Contrast 'p' and 'b' clearly:",
                        "target": "Please park the big blue bus",
                        "ipa": "/pliːz pɑːrk ðə bɪɡ bluː bʌs/",
                        "stress": "PLEASE PARK the BIG BLUE BUS",
                        "tip": "Let a small puff of air pop out on 'Please' and 'park' to separate /p/ from /b/.",
                    },
                    {
                        "prompt": "Contrast long /iː/ and short /ɪ/:",
                        "target": "This sheep wants to sleep on the ship",
                        "ipa": "/ðɪs ʃiːp wɑːnts tuː sliːp ɑːn ðə ʃɪp/",
                        "stress": "This SHEEP wants to SLEEP on the SHIP",
                        "tip": "Smile and hold 'sheep' and 'sleep' slightly longer than the quick vowel in 'ship'.",
                    },
                    {
                        "prompt": "Practice /v/ versus /f/:",
                        "target": "We drove five vans through the valley",
                        "ipa": "/wiː droʊv faɪv vænz θruː ðə ˈvæli/",
                        "stress": "We DROVE FIVE VANS through the VAL-ley",
                        "tip": "Rest your upper teeth on your lower lip and buzz your vocal cords for /v/.",
                    },
                ],
            },
        ],
    },
    {
        "id": "unit-2",
        "title": "Unit 2 · Real-World Speaking",
        "description": "Short roleplay prompts for cafes, directions, and daily plans.",
        "color": "#1cb0f6",
        "lessons": [
            {
                "id": "u2-l1",
                "title": "Ordering Coffee",
                "mode": "roleplay",
                "difficulty": 2,
                "xp_reward": 30,
                "icon": "☕",
                "focus_sounds": ["/æ/", "/r/", "intonation"],
                "scenario": "You are at a busy coffee shop. Order a drink, ask about size or milk, and reply naturally to the barista.",
                "starter": "Hi there! Welcome to Morning Cup. What can I get started for you today?",
                "exercises": [
                    {
                        "prompt": "Try answering naturally:",
                        "target": "I would like a medium iced latte with oat milk please",
                        "ipa": "/aɪ wʊd laɪk ə ˈmiːdiəm aɪst ˈlɑːteɪ wɪð oʊt mɪlk pliːz/",
                        "stress": "I'd LIKE a ME-dium iced LAT-te with OAT milk PLEASE",
                        "tip": "Lift your pitch slightly at the end of polite requests to sound warm and natural.",
                    }
                ],
            },
            {
                "id": "u2-l2",
                "title": "Asking Directions",
                "mode": "roleplay",
                "difficulty": 2,
                "xp_reward": 30,
                "icon": "🧭",
                "focus_sounds": ["/r/", "/w/", "linking"],
                "scenario": "You are looking for the nearest metro station. Ask a passerby politely and confirm how long it takes to walk there.",
                "starter": "Oh, sure! I know the area well. Where are you trying to get to?",
                "exercises": [
                    {
                        "prompt": "Practice linking words smoothly:",
                        "target": "Excuse me how do I get to the nearest train station",
                        "ipa": "/ɪkˈskjuːz miː haʊ duː aɪ ɡɛt tuː ðə ˈnɪrɪst treɪn ˈsteɪʃən/",
                        "stress": "Ex-CUSE me, HOW do I GET to the NEAR-est TRAIN sta-tion",
                        "tip": "Connect 'get to' lightly as one smooth beat instead of pausing harshly between words.",
                    }
                ],
            },
        ],
    },
    {
        "id": "unit-3",
        "title": "Unit 3 · Confidence & Flow",
        "description": "Tech interviews, storytelling rhythm, and linked connected speech.",
        "color": "#ce82ff",
        "lessons": [
            {
                "id": "u3-l1",
                "title": "Standup & Interviews",
                "mode": "roleplay",
                "difficulty": 3,
                "xp_reward": 40,
                "icon": "🎙️",
                "focus_sounds": ["sentence stress", "/tʃ/", "/dʒ/"],
                "scenario": "You are in a friendly English job interview. Briefly describe a project you enjoyed building and one challenge you solved.",
                "starter": "Tell me about a recent project you are proud of. What did you build?",
                "exercises": [
                    {
                        "prompt": "Deliver with steady, confident pacing:",
                        "target": "I built a web app that helps people practice speaking every day",
                        "ipa": "/aɪ bɪlt ə wɛb æp ðæt hɛlps ˈpiːpəl ˈpræktɪs ˈspiːkɪŋ ˈɛvri deɪ/",
                        "stress": "I BUILT a WEB app that HELPS peo-ple PRAC-tice SPEAK-ing EV-ery day",
                        "tip": "Pause briefly after 'web app' so your listener easily catches the second half of the sentence.",
                    }
                ],
            },
        ],
    },
]


def iter_lessons() -> list[dict[str, Any]]:
    """Return a flat ordered list of all lessons with unit metadata attached."""
    result: list[dict[str, Any]] = []
    for unit in UNITS:
        for lesson in unit["lessons"]:
            result.append(
                {
                    **lesson,
                    "unit_id": unit["id"],
                    "unit_title": unit["title"],
                    "unit_color": unit["color"],
                }
            )
    return result


def get_lesson(lesson_id: str | None) -> dict[str, Any]:
    """Look up a lesson by ID, falling back to the first lesson."""
    lessons = iter_lessons()
    if lesson_id:
        for lesson in lessons:
            if lesson["id"] == lesson_id:
                return lesson
    return lessons[0]


def get_next_lesson_id(completed_ids: list[str], current_lesson_id: str | None = None) -> str:
    """Pick the first incomplete lesson, or cycle cleanly after current_lesson_id."""
    lessons = iter_lessons()
    completed = set(completed_ids)
    for lesson in lessons:
        if lesson["id"] not in completed:
            return lesson["id"]
    if current_lesson_id:
        for idx, lesson in enumerate(lessons):
            if lesson["id"] == current_lesson_id:
                return lessons[(idx + 1) % len(lessons)]["id"]
    return lessons[0]["id"]
