# ==========================================================
# Copyright (c) 2026 ArtistBots
# All Rights Reserved.
#
# Project      : ArtistBots API Telegram Music Bot
# Powered By   : Artist
# Type         : API Based Telegram Music Bot
#
# Bot          : @ArtistApibot
# Channel      : https://t.me/artistbots
# GitHub       : https://github.com/elevenyts
#
# Unauthorized copying, modification, or redistribution
# of this source code without permission is prohibited.
# ==========================================================
"""Per-chat autoplay state.

Kept free of any Elevenyts imports on purpose, so buttons.py, calls.py and
the plugins can all import it without circular-import trouble.

NOTE: everything here lives in memory. If the bot restarts (or the Render
free instance spins down), autoplay goes back to OFF for every chat.
"""
import re

# After this many songs in one voice-chat session (autoplay ON), the bot
# says goodbye and leaves the voice chat.
LIMIT = 20

_enabled: dict = {}       # chat_id -> bool
_count: dict = {}         # chat_id -> songs played this session
_last_counted: dict = {}  # chat_id -> id of the last song that was counted
_played: dict = {}        # chat_id -> set of video ids already played
_titles: dict = {}        # chat_id -> set of normalized titles already played
_last_track: dict = {}    # chat_id -> last Track/Media that started playing
_anchor: dict = {}        # chat_id -> last song chosen by a USER (sets the mood)

# Words that don't change which song it is (different uploads of one song
# usually differ only by these).
_NOISE = re.compile(
    r"\b(official|video|music|lyrical|lyrics|lyric|audio|full|song|hd|4k|hq|"
    r"ft|feat|featuring|visualizer|remix|version|new)\b"
)


def norm_title(title) -> str:
    """Lower-case, drop bracket text and filler words, keep letters/digits."""
    t = (title or "").lower()
    t = re.sub(r"\(.*?\)|\[.*?\]", " ", t)   # closed brackets
    t = re.sub(r"[\(\[].*$", " ", t)           # cut-off bracket (truncated title)
    t = _NOISE.sub(" ", t)
    return re.sub(r"[^a-z0-9\u0900-\u097f]+", "", t)


def _same(a: str, b: str) -> bool:
    if not a or not b:
        return False
    if a == b:
        return True
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    if len(short) >= 8 and short in long_:
        return True
    return len(a) >= 12 and len(b) >= 12 and a[:14] == b[:14]


def _add_title(chat_id: int, title) -> None:
    n = norm_title(title)
    if n:
        _titles.setdefault(chat_id, set()).add(n)


def is_same_song(chat_id: int, title) -> bool:
    """True if a song with (nearly) this title already played this session."""
    n = norm_title(title)
    return any(_same(n, t) for t in _titles.get(chat_id, ()))


def is_enabled(chat_id: int) -> bool:
    return _enabled.get(chat_id, False)


def set_enabled(chat_id: int, value: bool) -> None:
    value = bool(value)
    was_on = _enabled.get(chat_id, False)
    _enabled[chat_id] = value
    if value and not was_on:
        # Start counting fresh. If a song is already playing it counts as 1.
        _count[chat_id] = 1 if chat_id in _last_track else 0


def toggle(chat_id: int) -> bool:
    set_enabled(chat_id, not is_enabled(chat_id))
    return is_enabled(chat_id)


def note_played(chat_id: int, media) -> None:
    """Call every time a song starts playing in a chat."""
    vid = getattr(media, "id", None)
    _last_track[chat_id] = media
    if getattr(media, "user", None) != "Autoplay":
        _anchor[chat_id] = media   # a human picked it -> this sets the mood
    if vid:
        _played.setdefault(chat_id, set()).add(vid)
    _add_title(chat_id, getattr(media, "title", None))
    # Repeating the same song (loop / replay) is not counted again.
    if vid is None or _last_counted.get(chat_id) != vid:
        _count[chat_id] = _count.get(chat_id, 0) + 1
        _last_counted[chat_id] = vid


def mark_played(chat_id: int, video_id: str, title=None) -> None:
    if video_id:
        _played.setdefault(chat_id, set()).add(video_id)
    if title:
        _add_title(chat_id, title)


def was_played(chat_id: int, video_id: str) -> bool:
    return video_id in _played.get(chat_id, set())


def get_last(chat_id: int):
    return _last_track.get(chat_id)


def get_anchor(chat_id: int):
    return _anchor.get(chat_id) or _last_track.get(chat_id)


def get_count(chat_id: int) -> int:
    return _count.get(chat_id, 0)


def limit_reached(chat_id: int) -> bool:
    return is_enabled(chat_id) and get_count(chat_id) >= LIMIT


def reset_session(chat_id: int) -> None:
    """Forget the current voice-chat session (the ON/OFF setting stays)."""
    _count.pop(chat_id, None)
    _last_counted.pop(chat_id, None)
    _played.pop(chat_id, None)
    _titles.pop(chat_id, None)
    _last_track.pop(chat_id, None)
    _anchor.pop(chat_id, None)


# ----------------------------------------------------------------------
# Mood / language detection (keyword based, only used to FILTER and as a
# fallback search - the main source of songs is YouTube's own Mix).
# ----------------------------------------------------------------------
_MOODS = {
    "sad": (
        "sad", "dard", "judai", "bewafa", "bewafaa", "tanha", "alvida", "rula",
        "aansu", "broken", "heartbreak", "cry", "tere bina", "bekhayali",
        "khamosh", "tadap", "yaad", "alone", "lonely", "hurt", "pain",
        "dil toota", "toota", "tootna", "rone", "ro ", "gum", "gam", "bichad",
        "kho gaya", "lost", "goodbye", "miss you", "sorry", "breakup",
        "\u0926\u0930\u094d\u0926", "\u091c\u0941\u0926\u093e\u0908",
    ),
    "party": (
        "party", "dj", "dance", "club", "bhangra", "nachle", "nacho", "dhol",
        "beat", "remix", "mashup", "banger", "workout", "gym", "sharaab",
        "daru", "high", "bass", "edm", "disco", "naach",
    ),
    "romantic": (
        "love", "ishq", "ishqa", "pyar", "pyaar", "mohabbat", "romantic",
        "dil", "hum tum", "tum hi", "sajna", "saajan", "kiss", "heart",
        "pehla", "ranjha", "sanam", "jaan", "tere naam",
    ),
    "chill": (
        "lofi", "lo-fi", "chill", "slowed", "reverb", "relax", "sleep",
        "acoustic", "unplugged", "calm",
    ),
}

# moods that clash with each other (used to throw out wrong-vibe results)
_CLASH = {
    "sad": ("party",),
    "party": ("sad", "chill"),
    "romantic": ("party",),
    "chill": ("party",),
}

_JUNK = (
    "jukebox", "nonstop", "non stop", "1 hour", "one hour", "hours", "mashup",
    "reaction", "trailer", "interview", "scene", "status", "shorts", "podcast",
    "full album", "playlist", "mix 20", "top 10", "top 20", "top 50", "best of",
    "karaoke", "cover by", "instrumental", "teaser", "making of", "behind the",
)


def _score(text: str) -> dict:
    t = (text or "").lower()
    return {m: sum(1 for w in words if w in t) for m, words in _MOODS.items()}


def detect_mood(*texts) -> str:
    """Return sad / party / romantic / chill, or '' if unclear."""
    total = {m: 0 for m in _MOODS}
    for tx in texts:
        for m, v in _score(tx).items():
            total[m] += v
    mood, best = max(total.items(), key=lambda kv: kv[1])
    return mood if best > 0 else ""



def detect_lang(*texts) -> str:
    """Return a language only when there is a reasonably clear signal."""
    t = " ".join(str(x or "") for x in texts).lower()

    if re.search(r"[\u0a00-\u0a7f]", t):
        return "punjabi"
    if re.search(r"[\u0900-\u097f]", t):
        return "hindi"

    punjabi = (
        "punjabi", "sidhu moose", "diljit", "ap dhillon",
        "karan aujla", "shubh", "amrinder gill", "gippy",
        "jazzy b", "jass manak", "jassie gill", "sartaj",
        "babbu maan", "harrdy sandhu", "guru randhawa",
    )
    hindi = (
        "hindi", "bollywood", "arijit", "shreya ghoshal",
        "sonu nigam", "kishore kumar", "lata mangeshkar",
        "udit narayan", "jubin nautiyal", "atif aslam",
        "vishal mishra", "darshan raval", "armaan malik",
        "ishq", "pyaar", "pyar", "mohabbat", "tum hi",
        "tere bina", "zindagi", "dard", "yaad", "aankhon",
        "kabhi", "sanam", "sajna", "mera", "mere", "teri",
        "hain", "hai kya",
    )
    english = (
        "english", "hollywood", "taylor swift", "ed sheeran",
        "justin bieber", "ariana grande", "weeknd",
        "bruno mars", "billie eilish", "dua lipa",
        "eminem", "coldplay", "imagine dragons",
    )

    if any(w in t for w in punjabi):
        return "punjabi"
    if any(w in t for w in hindi):
        return "hindi"
    if any(w in t for w in english):
        return "english"
    return "unknown"


def language_conflict(anchor_title, anchor_channel, cand_title, cand_channel=""):
    """Reject only when both languages are confidently identified."""
    source = detect_lang(anchor_title, anchor_channel)
    candidate = detect_lang(cand_title, cand_channel)
    return source != "unknown" and candidate != "unknown" and source != candidate


def candidate_score(anchor_title, anchor_channel, cand_title, cand_channel=""):
    """Higher score means a closer language, mood and artist match."""
    source_lang = detect_lang(anchor_title, anchor_channel)
    cand_lang = detect_lang(cand_title, cand_channel)
    score = 0

    if source_lang != "unknown" and cand_lang == source_lang:
        score += 8

    source_mood = detect_mood(anchor_title, anchor_channel)
    cand_moods = _score(cand_title)

    if source_mood:
        score += 5 if cand_moods.get(source_mood, 0) else 0
        if any(cand_moods.get(bad, 0) for bad in _CLASH.get(source_mood, ())):
            score -= 6

    source_artist = (anchor_channel or "").strip().lower()
    candidate_artist = (cand_channel or "").strip().lower()
    if source_artist and candidate_artist and source_artist == candidate_artist:
        score += 3

    return score


def is_junk(title: str) -> bool:
    t = (title or "").lower()
    return any(j in t for j in _JUNK)


def wrong_vibe(anchor_title: str, anchor_channel: str, cand_title: str) -> bool:
    """Reject a clearly conflicting mood, not an uncertain recommendation."""
    mood = detect_mood(anchor_title, anchor_channel)
    if not mood:
        return False
    cand = _score(cand_title)
    own = cand.get(mood, 0)
    return any(cand.get(bad, 0) > own for bad in _CLASH.get(mood, ()))


def mood_queries(title: str, channel: str = "") -> list:
    """Build fallback searches without inventing English or romantic defaults."""
    mood = detect_mood(title, channel)
    lang = detect_lang(title, channel)

    mood_terms = {
        "sad": "sad songs",
        "party": "party songs",
        "romantic": "romantic songs",
        "chill": "lofi chill songs",
    }
    base = mood_terms.get(mood, "songs")

    qs = []
    if lang != "unknown":
        qs.append(f"{lang} {base}")
        qs.append(f"best {lang} {base} official audio")
    elif mood:
        qs.append(base)
        qs.append(f"best {base} official audio")

    if title:
        qs.append(f"songs similar to {title}")
    if channel:
        qs.append(f"{channel} similar songs")

    return list(dict.fromkeys(qs))
