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
            {
                "id": "u1-l3",
                "title": "Tricky Consonants",
                "mode": "pronunciation",
                "difficulty": 1,
                "xp_reward": 25,
                "icon": "🗣️",
                "focus_sounds": ["/r/", "/l/", "/θ/"],
                "exercises": [
                    {
                        "prompt": "Separate /r/ and /l/ smoothly:",
                        "target": "The bright red light glows really late",
                        "ipa": "/ðə braɪt rɛd laɪt ɡloʊz ˈrɪəli leɪt/",
                        "stress": "The BRIGHT RED LIGHT glows REAL-ly LATE",
                        "tip": "Curl your tongue back slightly without touching the roof for /r/, and tap the ridge behind your top teeth for /l/.",
                    },
                    {
                        "prompt": "Keep both 'th' sounds gentle:",
                        "target": "I think both brothers threw the ball together",
                        "ipa": "/aɪ θɪŋk boʊθ ˈbrʌðərz θruː ðə bɔːl təˈɡɛðər/",
                        "stress": "I THINK BOTH BRO-thers THREW the BALL to-GE-ther",
                        "tip": "Unvoiced /θ/ in 'think' uses breath only; voiced /ð/ in 'brothers' and 'together' adds a gentle buzz.",
                    },
                    {
                        "prompt": "Practice crisp /w/ and /v/:",
                        "target": "Very warm weather welcomed us this week",
                        "ipa": "/ˈvɛri wɔːrm ˈwɛðər ˈwɛlkəmd ʌs ðɪs wiːk/",
                        "stress": "VE-ry WARM WEA-ther WEL-comed us this WEEK",
                        "tip": "Round your lips into an 'o' for /w/, and touch your top teeth gently to your lower lip for /v/.",
                    },
                ],
            },
            {
                "id": "u1-l4",
                "title": "Word Stress & Rhythm",
                "mode": "pronunciation",
                "difficulty": 2,
                "xp_reward": 30,
                "icon": "🎵",
                "focus_sounds": ["/ə/", "word stress"],
                "exercises": [
                    {
                        "prompt": "Hit the stressed syllable strongly:",
                        "target": "I am developing a comfortable morning routine",
                        "ipa": "/aɪ æm dɪˈvɛləpɪŋ ə ˈkʌmfərtəbəl ˈmɔːrnɪŋ ruːˈtiːn/",
                        "stress": "I'm de-VEL-op-ing a COMF-ter-ble MORN-ing rou-TINE",
                        "tip": "Keep unstressed vowels short and relaxed with a soft 'uh' sound (schwa).",
                    },
                    {
                        "prompt": "Stress the action words naturally:",
                        "target": "Tomorrow afternoon we will discuss the project budget",
                        "ipa": "/təˈmɔːroʊ ˌæftərˈnuːn wiː wɪl dɪˈskʌs ðə ˈprɑːdʒɛkt ˈbʌdʒɪt/",
                        "stress": "To-MOR-row after-NOON we'll dis-CUSS the PRO-ject BUD-get",
                        "tip": "Make stressed syllables slightly louder, longer, and higher in pitch.",
                    },
                    {
                        "prompt": "Feel the bounce of English rhythm:",
                        "target": "Actually it is surprisingly easy to remember",
                        "ipa": "/ˈæktʃuəli ɪt ɪz sərˈpraɪzɪŋli ˈiːzi tuː rɪˈmɛmbər/",
                        "stress": "AC-tual-ly it's sur-PRI-sing-ly EA-sy to re-MEM-ber",
                        "tip": "Glide quickly over 'it is' and 'to' so your main content words stand out.",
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
            {
                "id": "u2-l3",
                "title": "Dining Out",
                "mode": "roleplay",
                "difficulty": 2,
                "xp_reward": 35,
                "icon": "🍽️",
                "focus_sounds": ["/ʃ/", "/tʃ/", "polite requests"],
                "scenario": "You are at a cozy bistro for dinner. Ask the server for a recommendation, check if a dish has nuts or dairy, and place your order.",
                "starter": "Good evening! Welcome in. Are you ready to order, or would you like a recommendation from the menu?",
                "exercises": [
                    {
                        "prompt": "Try ordering politely:",
                        "target": "What do you recommend for someone who likes spicy food",
                        "ipa": "/wʌt duː juː ˌrɛkəˈmɛnd fɔːr ˈsʌmwʌn huː laɪks ˈspaɪsi fuːd/",
                        "stress": "WHAT do you re-com-MEND for SOME-one who LIKES SPI-cy FOOD",
                        "tip": "Let your voice rise gently on 'recommend' and fall warmly at the end of 'food'.",
                    }
                ],
            },
            {
                "id": "u2-l4",
                "title": "Shopping & Returns",
                "mode": "roleplay",
                "difficulty": 2,
                "xp_reward": 35,
                "icon": "🛍️",
                "focus_sounds": ["/z/", "/s/", "intonation"],
                "scenario": "You bought a jacket that is slightly too big. Explain the issue politely to the store assistant and ask to exchange it for a smaller size.",
                "starter": "Hi there! Welcome back. How can I help you today?",
                "exercises": [
                    {
                        "prompt": "Ask to exchange an item:",
                        "target": "Could I exchange this jacket for a medium size please",
                        "ipa": "/kʊd aɪ ɪksˈtʃeɪndʒ ðɪs ˈdʒækɪt fɔːr ə ˈmiːdiəm saɪz pliːz/",
                        "stress": "Could I ex-CHANGE this JAC-ket for a ME-dium SIZE please",
                        "tip": "Buzz the final /z/ in 'size' and 'please' so they sound natural and crisp.",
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
            {
                "id": "u3-l2",
                "title": "Natural Intonation",
                "mode": "pronunciation",
                "difficulty": 2,
                "xp_reward": 30,
                "icon": "〰️",
                "focus_sounds": ["intonation", "sentence stress"],
                "exercises": [
                    {
                        "prompt": "Lift your pitch on the yes/no question:",
                        "target": "Are you free to grab a quick lunch after the meeting",
                        "ipa": "/ɑːr juː friː tuː ɡræb ə kwɪk lʌntʃ ˈæftər ðə ˈmiːtɪŋ/",
                        "stress": "Are you FREE to GRAB a QUICK LUNCH after the MEE-ting?",
                        "tip": "Raise your voice steadily on the last syllable of 'meeting' to clearly signal a friendly question.",
                    },
                    {
                        "prompt": "Use rising-rising-falling pitch for a list:",
                        "target": "We need fresh bread ripe tomatoes and olive oil",
                        "ipa": "/wiː niːd frɛʃ brɛd raɪp təˈmeɪtoʊz ænd ˈɑːlɪv ɔɪl/",
                        "stress": "We NEED fresh BREAD, ripe to-MA-toes, and O-live OIL",
                        "tip": "Keep pitch slightly up after 'bread' and 'tomatoes', then drop cleanly on 'oil' to finish.",
                    },
                    {
                        "prompt": "Sound genuinely warm and enthusiastic:",
                        "target": "That sounds like a fantastic idea let us try it",
                        "ipa": "/ðæt saʊndz laɪk ə fænˈtæstɪk aɪˈdiːə lɛt ʌs traɪ ɪt/",
                        "stress": "That SOUNDS like a fan-TAS-tic i-DEA, let's TRY it!",
                        "tip": "Step your pitch noticeably higher on 'TAS' in 'fantastic' to show excitement naturally.",
                    },
                ],
            },
            {
                "id": "u3-l3",
                "title": "Making Small Talk",
                "mode": "roleplay",
                "difficulty": 2,
                "xp_reward": 35,
                "icon": "💬",
                "focus_sounds": ["intonation", "linking"],
                "scenario": "You are chatting with a new coworker before a meeting starts. Talk about your weekend, ask about theirs, and keep the conversation friendly.",
                "starter": "Hey! How was your weekend? Did you get up to anything fun?",
                "exercises": [
                    {
                        "prompt": "Keep the conversation flowing:",
                        "target": "It was super relaxing thanks how about your weekend",
                        "ipa": "/ɪt wʌz ˈsuːpər rɪˈlæksɪŋ θæŋks haʊ əˈbaʊt jɔːr ˈwiːkɛnd/",
                        "stress": "It was SU-per re-LAX-ing, THANKS! How a-BOUT YOUR week-end?",
                        "tip": "Put extra warmth on 'your' to bounce the question naturally back to your partner.",
                    }
                ],
            },
        ],
    },
    {
        "id": "unit-4",
        "title": "Unit 4 · Travel & Everyday Life",
        "description": "Navigate airports, connected speech, and doctor visits smoothly.",
        "color": "#f59e0b",
        "lessons": [
            {
                "id": "u4-l1",
                "title": "Airport & Check-In",
                "mode": "roleplay",
                "difficulty": 2,
                "xp_reward": 35,
                "icon": "✈️",
                "focus_sounds": ["/dʒ/", "/t/", "clear numbers"],
                "scenario": "You are checking in at the airport counter. Confirm your destination, ask for a window or aisle seat, and check your suitcase.",
                "starter": "Good morning! Where are you flying to today, and may I see your passport?",
                "exercises": [
                    {
                        "prompt": "Ask about your seat preference:",
                        "target": "Is there a window seat available near the front please",
                        "ipa": "/ɪz ðɛr ə ˈwɪndoʊ siːt əˈveɪləbəl nɪr ðə frʌnt pliːz/",
                        "stress": "Is there a WIN-dow seat a-VAIL-a-ble near the FRONT please?",
                        "tip": "Pronounce the /t/ in 'seat' lightly and keep 'available' flowing smoothly on the second syllable.",
                    }
                ],
            },
            {
                "id": "u4-l2",
                "title": "Connected Speech",
                "mode": "pronunciation",
                "difficulty": 3,
                "xp_reward": 35,
                "icon": "🔗",
                "focus_sounds": ["linking", "contractions"],
                "exercises": [
                    {
                        "prompt": "Link consonants to vowels smoothly:",
                        "target": "Turn off the alarm and pick up your bag",
                        "ipa": "/tɜːrn ɔːf ði əˈlɑːrm ænd pɪk ʌp jɔːr bæɡ/",
                        "stress": "TURN-off the a-LARM and PICK-up your BAG",
                        "tip": "Say 'turn off' as 'tur-noff' and 'pick up' as 'pi-kup' for natural fluent speed.",
                    },
                    {
                        "prompt": "Blend everyday contractions naturally:",
                        "target": "I should have called earlier when I got home",
                        "ipa": "/aɪ ʃʊd hæv kɔːld ˈɜːrliər wɛn aɪ ɡɑːt hoʊm/",
                        "stress": "I should've CALLED EAR-lier when I GOT HOME",
                        "tip": "Let 'should have' flow quickly as 'should-uhv' instead of separating two heavy words.",
                    },
                    {
                        "prompt": "Glide smoothly across vowel links:",
                        "target": "Go ahead and ask her if she wants to come",
                        "ipa": "/ɡoʊ əˈhɛd ænd æsk hɜːr ɪf ʃiː wɑːnts tuː kʌm/",
                        "stress": "GO a-HEAD and ASK her if she WANTS to COME",
                        "tip": "Slide softly from 'go' into 'ahead' with a tiny /w/ glide so there is no awkward stop.",
                    },
                ],
            },
            {
                "id": "u4-l3",
                "title": "Doctor's Visit",
                "mode": "roleplay",
                "difficulty": 3,
                "xp_reward": 40,
                "icon": "🩺",
                "focus_sounds": ["/k/", "/θ/", "clarity"],
                "scenario": "You are visiting a clinic with a mild cold. Describe when your symptoms started, ask what medicine helps, and confirm how long to rest.",
                "starter": "Hi, thanks for coming in. What seems to be bothering you today?",
                "exercises": [
                    {
                        "prompt": "Explain your symptoms clearly:",
                        "target": "I have had a sore throat and a slight cough since Tuesday",
                        "ipa": "/aɪ hæv hæd ə sɔːr θroʊt ænd ə slaɪt kɔːf sɪns ˈtuːzdeɪ/",
                        "stress": "I've had a SORE THROAT and a slight COUGH since TUES-day",
                        "tip": "Slow down slightly on key medical words like 'throat', 'cough', and 'Tuesday' for crystal clarity.",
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
