"""Structured Duolingo-like speaking, accent reduction, and pronunciation curriculum."""

from __future__ import annotations

from typing import Any

TRACKS: list[dict[str, Any]] = [
    {
        "id": "minimal_pairs",
        "title": "Core Sounds & Minimal Pairs",
        "description": "Separate tricky consonant contrasts like TH, P/B, V/F, and R/L.",
        "badge": "Unit 1",
        "color": "#58cc02",
        "drills": [
            {
                "id": "mp_th_1",
                "level": "beginner",
                "title": "Voiceless TH (/θ/)",
                "target_text": "I think three things through carefully.",
                "stress_guide": "I THINK THREE things THROUGH CARE-ful-ly.",
                "ipa": "/aɪ θɪŋk θriː θɪŋz θruː ˈkɛərfəli/",
                "focus_sounds": ["/θ/", "/r/"],
                "tip": "Place the tip of your tongue gently between your upper and lower teeth and push air out without vibrating your throat.",
            },
            {
                "id": "mp_pb_1",
                "level": "beginner",
                "title": "Aspirated P vs B (/p/ vs /b/)",
                "target_text": "Please pack the big blue paper bag.",
                "stress_guide": "PLEASE PACK the BIG BLUE PA-per BAG.",
                "ipa": "/pliːz pæk ðə bɪɡ bluː ˈpeɪpər bæɡ/",
                "focus_sounds": ["/p/", "/b/"],
                "tip": "Release a strong puff of air on /p/ (like a tiny tissue-blowing pop). Keep /b/ soft and voiced from the throat.",
            },
            {
                "id": "mp_vf_1",
                "level": "intermediate",
                "title": "F vs V Contrast (/f/ vs /v/)",
                "target_text": "Five very fine voices travel far.",
                "stress_guide": "FIVE VE-ry FINE VOI-ces TRA-vel FAR.",
                "ipa": "/faɪv ˈvɛri faɪn ˈvɔɪsɪz ˈtrævəl fɑːr/",
                "focus_sounds": ["/f/", "/v/"],
                "tip": "Rest your upper teeth lightly on your lower lip for both sounds. Turn your voice on for /v/ so your lip buzzes.",
            },
            {
                "id": "mp_rl_1",
                "level": "intermediate",
                "title": "R vs L Glide (/r/ vs /l/)",
                "target_text": "The red light really rolls along the road.",
                "stress_guide": "The RED LIGHT REA-lly ROLLS a-LONG the ROAD.",
                "ipa": "/ðə rɛd laɪt ˈriːəli roʊlz əˈlɔːŋ ðə roʊd/",
                "focus_sounds": ["/r/", "/l/"],
                "tip": "For English /r/, curl or bunch your tongue back without touching the roof of your mouth. For /l/, touch the ridge behind your top teeth.",
            },
        ],
    },
    {
        "id": "vowel_clarity",
        "title": "Vowel Length & Clarity",
        "description": "Master tense vs lax vowels so 'ship' never sounds like 'sheep'.",
        "badge": "Unit 2",
        "color": "#1cb0f6",
        "drills": [
            {
                "id": "vc_iy_ih",
                "level": "beginner",
                "title": "Ship vs Sheep (/ɪ/ vs /iː/)",
                "target_text": "This big ship carries six green sheep.",
                "stress_guide": "This BIG SHIP CA-rries SIX GREEN SHEEP.",
                "ipa": "/ðɪs bɪɡ ʃɪp ˈkæriz sɪks ɡriːn ʃiːp/",
                "focus_sounds": ["/ɪ/", "/iː/"],
                "tip": "Keep /ɪ/ short and relaxed with your jaw slightly dropped. Stretch /iː/ longer with corners of your mouth pulled slightly wide.",
            },
            {
                "id": "vc_uh_uw",
                "level": "intermediate",
                "title": "Full vs Fool (/ʊ/ vs /uː/)",
                "target_text": "Look at the good book inside the cool pool.",
                "stress_guide": "LOOK at the GOOD BOOK in-SIDE the COOL POOL.",
                "ipa": "/lʊk æt ðə ɡʊd bʊk ɪnˈsaɪd ðə kuːl puːl/",
                "focus_sounds": ["/ʊ/", "/uː/"],
                "tip": "For /ʊ/, keep lips barely rounded and relaxed. For /uː/, round your lips tightly forward and hold the sound slightly longer.",
            },
        ],
    },
    {
        "id": "word_stress",
        "title": "Word Stress & Rhythm",
        "description": "Build natural English stress-timed rhythm and schwa reduction.",
        "badge": "Unit 3",
        "color": "#ff9600",
        "drills": [
            {
                "id": "ws_schwa_1",
                "level": "intermediate",
                "title": "Schwa Reduction (/ə/)",
                "target_text": "We have a comfortable schedule tomorrow afternoon.",
                "stress_guide": "We HAVE a COM-ftə-bəl SCHE-dule tə-MA-row af-ter-NOON.",
                "ipa": "/wi hæv ə ˈkʌmfərtəbəl ˈskɛdʒuːl təˈmɑːroʊ ˌæftərˈnuːn/",
                "focus_sounds": ["/ə/", "word_stress"],
                "tip": "Compress unstressed syllables into a quick, neutral /ə/ sound so the stressed syllables stand out clearly.",
            },
            {
                "id": "ws_noun_verb",
                "level": "advanced",
                "title": "Noun vs Verb Stress Shift",
                "target_text": "I want to preSENT a great PREsent on this PROject.",
                "stress_guide": "I WANT to pre-SENT a GREAT PRE-sent on this PRO-ject.",
                "ipa": "/aɪ wɑːnt tu prɪˈzɛnt ə ɡreɪt ˈprɛzənt ɑːn ðɪs ˈprɑːdʒɛkt/",
                "focus_sounds": ["word_stress"],
                "tip": "Two-syllable nouns typically stress the first syllable (PRE-sent), while the matching verb stresses the second (pre-SENT).",
            },
        ],
    },
    {
        "id": "connected_speech",
        "title": "Connected Speech & Linking",
        "description": "Link words smoothly instead of pausing robotically between every word.",
        "badge": "Unit 4",
        "color": "#ce82ff",
        "drills": [
            {
                "id": "cs_linking_1",
                "level": "intermediate",
                "title": "Consonant-to-Vowel Linking",
                "target_text": "Pick it up and put it on an empty desk.",
                "stress_guide": "PI-ki-TUP and PU-ti-TO-nən EMP-ty DESK.",
                "ipa": "/ˈpɪkɪtʌp ænd ˈpʊtɪtɑːn ən ˈɛmpti dɛsk/",
                "focus_sounds": ["linking", "flap_t"],
                "tip": "Slide each final consonant directly into the next vowel sound without inserting a glottal stop.",
            },
            {
                "id": "cs_reductions_1",
                "level": "advanced",
                "title": "Natural Function Word Reductions",
                "target_text": "Should we go to the corner cafe for a cup of coffee?",
                "stress_guide": "SHOULD we GO tə ðə COR-ner ca-FE fər ə CUP əv COF-fee?",
                "ipa": "/ʃʊd wi ɡoʊ tə ðə ˈkɔːrnər kæˈfeɪ fər ə kʌp əv ˈkɔːfi/",
                "focus_sounds": ["/ə/", "linking"],
                "tip": "Shrink small grammar words ('to', 'for', 'of', 'a') so they glide quickly between the meaning words.",
            },
        ],
    },
    {
        "id": "shadowing",
        "title": "Real-World Shadowing",
        "description": "Practice pitch, intonation, and confidence in workplace and daily dialogue.",
        "badge": "Unit 5",
        "color": "#ff4b4b",
        "drills": [
            {
                "id": "sh_interview_1",
                "level": "advanced",
                "title": "Confident Introduction Pitch",
                "target_text": "Hi, I'm excited to walk you through how I solved that problem.",
                "stress_guide": "HI, I'm ex-CI-ted to WALK you THROUGH how I SOLVED that PROB-lem.",
                "ipa": "/haɪ aɪm ɪkˈsaɪtɪd tə wɔːk ju θruː haʊ aɪ sɑːlvd ðæt ˈprɑːbləm/",
                "focus_sounds": ["intonation", "/θ/"],
                "tip": "Start with warm energy on 'Hi', step up slightly on 'excited' and 'solved', and fall smoothly at the end to sound confident.",
            },
            {
                "id": "sh_meeting_1",
                "level": "advanced",
                "title": "Polite Clarification Intonation",
                "target_text": "Could you clarify the deadline before we wrap up today?",
                "stress_guide": "Could you CLA-ri-fy the DEAD-line be-FORE we WRAP up to-DAY?",
                "ipa": "/kʊd ju ˈklærəfaɪ ðə ˈdɛdlaɪn bɪˈfɔːr wi ræp ʌp təˈdeɪ/",
                "focus_sounds": ["intonation", "linking"],
                "tip": "Use a gentle rising contour at the end because this is a yes/no question.",
            },
        ],
    },
]

PHONEME_GUIDE: dict[str, dict[str, Any]] = {
    "/θ/": {
        "name": "Voiceless Dental Fricative (TH as in 'think')",
        "placement": "Slide the tip of your tongue gently between your top and bottom front teeth.",
        "air_and_voice": "Blow steady air quietly. Your vocal cords should stay completely still (unvoiced).",
        "common_mistake": "Replacing /θ/ with /s/, /t/, or /f/.",
        "minimal_pairs": ["think / sink", "three / tree", "math / pass", "thin / fin"],
    },
    "/ð/": {
        "name": "Voiced Dental Fricative (TH as in 'this')",
        "placement": "Same tongue position between the teeth as /θ/.",
        "air_and_voice": "Turn your voice on so your tongue tip vibrates slightly against your top teeth.",
        "common_mistake": "Replacing /ð/ with /d/ or /z/.",
        "minimal_pairs": ["this / dis", "breathe / breeze", "they / day"],
    },
    "/p/": {
        "name": "Voiceless Bilabial Plosive (aspirated P)",
        "placement": "Press both lips together cleanly, build slight air pressure, then release.",
        "air_and_voice": "Release a crisp puff of air when /p/ starts a stressed syllable. No throat vibration.",
        "common_mistake": "Under-aspirating /p/ so it sounds like /b/ (e.g., 'park' sounding like 'bark').",
        "minimal_pairs": ["pack / back", "pie / buy", "park / bark", "cap / cab"],
    },
    "/b/": {
        "name": "Voiced Bilabial Plosive",
        "placement": "Close both lips lightly without forcing excess air.",
        "air_and_voice": "Hum softly with your vocal cords as you release.",
        "common_mistake": "Confusing /b/ with /p/ at the start or end of words.",
        "minimal_pairs": ["bat / pat", "big / pig", "robe / rope"],
    },
    "/v/": {
        "name": "Voiced Labiodental Fricative",
        "placement": "Lightly touch your top front teeth to the wet inner edge of your bottom lip.",
        "air_and_voice": "Push air through while vibrating your vocal cords.",
        "common_mistake": "Pronouncing /v/ as /f/ or /w/.",
        "minimal_pairs": ["vine / fine", "very / ferry", "vest / west"],
    },
    "/f/": {
        "name": "Voiceless Labiodental Fricative",
        "placement": "Upper teeth resting lightly on your lower lip.",
        "air_and_voice": "Smooth continuous air stream with no voice vibration.",
        "common_mistake": "Stopping air too sharply or adding voice.",
        "minimal_pairs": ["fan / van", "fast / vast", "safe / save"],
    },
    "/r/": {
        "name": "English Approximant R",
        "placement": "Pull the body of your tongue slightly back and raise the sides against your back upper teeth. Never tap the ridge.",
        "air_and_voice": "Voiced smooth glide with slight lip rounding at the start of words.",
        "common_mistake": "Rolling or tapping /r/ like /ɾ/ or pronouncing it as /l/.",
        "minimal_pairs": ["road / load", "right / light", "read / lead"],
    },
    "/l/": {
        "name": "Alveolar Lateral Approximant",
        "placement": "Press the tip of your tongue firmly against the bumpy ridge right behind your top front teeth.",
        "air_and_voice": "Let voiced air flow around the sides of your tongue.",
        "common_mistake": "Losing contact at the front of the mouth.",
        "minimal_pairs": ["light / right", "lock / rock", "play / pray"],
    },
    "/ɪ/": {
        "name": "Short Lax Vowel (as in 'ship')",
        "placement": "Jaw slightly open, tongue mid-high and relaxed, lips completely neutral.",
        "air_and_voice": "Keep the vowel quick and short.",
        "common_mistake": "Stretching it into /iː/ so 'live' sounds like 'leave'.",
        "minimal_pairs": ["ship / sheep", "sit / seat", "bit / beat", "live / leave"],
    },
    "/iː/": {
        "name": "Long Tense Vowel (as in 'sheep')",
        "placement": "Tongue high and forward near the roof of the mouth, slight gentle smile.",
        "air_and_voice": "Hold slightly longer with steady muscle tension.",
        "common_mistake": "Cutting it too short so 'feet' sounds like 'fit'.",
        "minimal_pairs": ["sheep / ship", "seat / sit", "feet / fit"],
    },
    "/ə/": {
        "name": "Schwa (Neutral Unstressed Vowel)",
        "placement": "Completely relax your jaw, tongue, and lips to the dead center of your mouth.",
        "air_and_voice": "Ultra-short, quiet 'uh' sound in unstressed syllables.",
        "common_mistake": "Over-pronouncing every written vowel letter equally.",
        "minimal_pairs": ["banana (bə-NA-nə)", "support (sə-PORT)", "about (ə-BOUT)"],
    },
}


def find_drill(drill_id: str) -> dict[str, Any] | None:
    """Look up a single drill by ID along with its track metadata."""
    for track in TRACKS:
        for drill in track["drills"]:
            if drill["id"] == drill_id:
                return {**drill, "track_id": track["id"], "track_title": track["title"]}
    return None
