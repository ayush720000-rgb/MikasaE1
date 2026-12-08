"""Local (no-AI) game content engine for Mikasa.

Everything here is stdlib-only and synchronous. Each generator validates its
output before returning it, records the pick in a persistent recency history,
and updates lightweight metrics. Picks are atomic under one lock, so concurrent
chats can never be handed the same fresh item at the same moment.
"""

from typing import Any, Callable, Iterable
import atexit
import json
import logging
import os
import random
import re
import tempfile
import threading
import time

from . import game_data as D, game_data_hush as H, game_data_text as T


log = logging.getLogger(__name__)

DATA_DIR = os.getenv("DATA_DIR", "").strip() or (
    os.path.join(tempfile.gettempdir(), "mikasa-data")
    if os.getenv("MONGODB_URI", "").strip()
    else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the bot/ folder
)
os.makedirs(DATA_DIR, exist_ok=True)
# Set by mikasa_parts.main_database through configure_store(): game history lives in the store.
STORE_KEY = "game_history"
_store_get = None
_store_set = None
HISTORY_CAP = 3000  # max remembered picks per bucket
SAVE_INTERVAL = 1.0  # seconds between disk writes (dirty flag in between)
CATEGORY_MEMORY = 4  # how many recent categories get a rotation penalty
CATEGORY_PENALTY = 0.25

# ═════════════════════════ metrics ═════════════════════════


class Metrics:
    """Counters only; cheap and thread-safe enough (guarded by the engine lock)."""

    def __init__(self) -> None:
        self.generated: dict[str, int] = {}
        self.validated: dict[str, int] = {}
        self.rejected: dict[str, int] = {}
        self.repeats: dict[str, int] = {}  # picks that re-used something inside the recency window
        self.fallbacks: dict[str, int] = {}  # window exhausted -> least-recently-used reuse
        self.started = time.time()

    @staticmethod
    def _inc(d: dict[str, int], k: str, n: int = 1) -> None:
        d[k] = d.get(k, 0) + n

    def snapshot(self) -> dict[str, Any]:
        total = sum(self.generated.values())
        rep = sum(self.repeats.values())
        return {
            "local_generated": dict(self.generated),
            "validated": dict(self.validated),
            "rejected": dict(self.rejected),
            "repeat_picks": dict(self.repeats),
            "lru_fallbacks": dict(self.fallbacks),
            "repeat_rate": round(rep / total, 4) if total else 0.0,
            "uptime_s": int(time.time() - self.started),
        }


# ═════════════════════════ engine ═════════════════════════


class Engine:
    def __init__(self, path: str | None = None) -> None:
        self.path = path  # None: use the store (the normal case)
        self.lock = threading.RLock()
        self.metrics = Metrics()
        self._hist: dict[str, list[str]] = {}
        self._cats: dict[str, list[str]] = {}
        self._dirty = False
        self._last_save = 0.0
        self._load()

    # ── persistence ──
    def _read_raw(self):
        """The saved payload: from the store, or from self.path when this engine was given a file."""
        if self.path is None:
            return _store_get(STORE_KEY) if _store_get else None
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except FileNotFoundError:
            return None

    def _load(self) -> None:
        try:
            raw = self._read_raw()
            hist = raw.get("hist", {}) if isinstance(raw, dict) else {}
            cats = raw.get("cats", {}) if isinstance(raw, dict) else {}
            self._hist = {
                str(k): [x for x in v if isinstance(x, str)][-HISTORY_CAP:]
                for k, v in hist.items()
                if isinstance(v, list)
            }
            self._cats = {
                str(k): [x for x in v if isinstance(x, str)][-CATEGORY_MEMORY * 2 :]
                for k, v in cats.items()
                if isinstance(v, list)
            }
        except Exception as exc:  # corrupt data must never stop a game
            log.warning("Game history unreadable (%s); starting fresh", exc)
            self._hist, self._cats = {}, {}

    def reload(self) -> None:
        """Read the history again (used once the store is ready, after this engine was created)."""
        with self.lock:
            self._load()

    def flush(self) -> None:
        with self.lock:
            if not self._dirty:
                return
            payload = {"hist": self._hist, "cats": self._cats}
            if self.path is None:
                if _store_set is None:
                    return
                try:
                    _store_set(STORE_KEY, payload)
                    self._dirty = False
                    self._last_save = time.time()
                except Exception as exc:
                    log.warning("Could not save game history: %s", exc)
                return
            directory = os.path.dirname(self.path) or "."
            fd, tmp = tempfile.mkstemp(prefix=".game-history-", suffix=".tmp", dir=directory)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    json.dump(payload, fh, ensure_ascii=False)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp, self.path)
                self._dirty = False
                self._last_save = time.time()
            except Exception as exc:
                log.warning("Could not save game history: %s", exc)
            finally:
                if os.path.exists(tmp):
                    try:
                        os.unlink(tmp)
                    except OSError:
                        pass

    def _touch(self) -> None:
        self._dirty = True
        if time.time() - self._last_save >= SAVE_INTERVAL:
            self.flush()

    # ── core picker ──
    def pick(
        self,
        bucket: str,
        items: list[Any],
        n: int = 1,
        key: Callable[[Any], str] = str,
        cat: Callable[[Any], str] | None = None,
        window_ratio: float = 0.8,
        game: str | None = None,
        unique: bool = True,
    ) -> list[Any]:
        """Pick n items, preferring unseen ones, rotating categories, atomically recording."""
        if not items:
            return []
        game = game or bucket.split(":")[0]
        with self.lock:
            hist = self._hist.setdefault(bucket, [])
            cats = self._cats.setdefault(bucket, [])
            out: list[Any] = []
            chosen_keys: set[str] = set()
            for _ in range(n):
                window = max(1, int(len(items) * window_ratio))
                tail = hist[-window:]
                tail_set = set(tail)
                avoid = tail_set | chosen_keys if unique else tail_set
                fresh = [it for it in items if key(it) not in avoid]
                if fresh:
                    recent_cats = set(cats[-CATEGORY_MEMORY:])
                    weights = [CATEGORY_PENALTY if cat and cat(it) in recent_cats else 1.0 for it in fresh]
                    choice = random.choices(fresh, weights=weights, k=1)[0]
                else:
                    # whole pool inside the window: reuse the least recently used quarter
                    last_idx = {k: i for i, k in enumerate(hist)}
                    pool_ = [it for it in items if key(it) not in chosen_keys] if unique else items
                    ranked = sorted(pool_ or items, key=lambda it: last_idx.get(key(it), -1))
                    choice = random.choice(ranked[: max(1, len(ranked) // 4)])
                    Metrics._inc(self.metrics.fallbacks, game)
                if key(choice) in tail_set:
                    Metrics._inc(self.metrics.repeats, game)
                hist.append(key(choice))
                chosen_keys.add(key(choice))
                if cat:
                    cats.append(cat(choice))
                    del cats[: -CATEGORY_MEMORY * 2]
                del hist[:-HISTORY_CAP]
                Metrics._inc(self.metrics.generated, game)
                out.append(choice)
            self._touch()
            if sum(self.metrics.generated.values()) % 1000 == 0:
                log.info("Local game metrics: %s", self.metrics.snapshot())
            return out

    def recent(self, bucket: str, k: int) -> list[str]:
        with self.lock:
            return list(self._hist.get(bucket, [])[-k:])

    def ok(self, game: str) -> None:
        with self.lock:
            Metrics._inc(self.metrics.validated, game)

    def bad(self, game: str) -> None:
        with self.lock:
            Metrics._inc(self.metrics.rejected, game)


_engine: Engine | None = None
_engine_lock = threading.Lock()


def get_engine() -> Engine:
    global _engine
    with _engine_lock:
        if _engine is None:
            _engine = Engine()
            atexit.register(_engine.flush)
        return _engine


# ═════════════════════════ validators ═════════════════════════
_ALPHA = re.compile(r"[a-z]+")


def _is_word(w: str, lo: int, hi: int) -> bool:
    return bool(_ALPHA.fullmatch(w)) and lo <= len(w) <= hi


def validate_rapid(diff: str, s: str) -> bool:
    if not isinstance(s, str) or "  " in s or s != s.strip():
        return False
    words = s.split(" ")
    if diff == "easy":
        return bool(re.fullmatch(r"[a-z]+( [a-z]+){2,8}", s))
    if diff == "medium":
        return 5 <= len(words) <= 14 and s[0].isupper() and s.endswith(".")
    if diff == "hard":
        return len(words) >= 7 and s[0].isupper() and s[-1] in ".!?"
    return False


def _fix_articles(s: str) -> str:
    return re.sub(
        r"\b([Aa])n? ([A-Za-z]+)",
        lambda m: f"{m.group(1)}{'n' if m.group(2)[0].lower() in 'aeiou' else ''} {m.group(2)}",
        s,
    )


# ═════════════════════════ Common words ═════════════════════════
# Everyday English words (data/common_words.txt, built by tools/build_common_words.py).
# Word games draw their answers from here so players see ordinary words, not rare dictionary entries.
_COMMON_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "common_words.txt")
_common_cache: list[str] | None = None


def common_words(lo: int, hi: int) -> list[str]:
    """Everyday words with lo..hi letters, most common first."""
    global _common_cache
    if _common_cache is None:
        try:
            with open(_COMMON_PATH, encoding="utf-8") as fh:
                _common_cache = [w.strip() for w in fh if w.strip()]
        except OSError:
            log.warning("Common word list missing; word games fall back to their own lists", exc_info=True)
            _common_cache = []
    return [w for w in _common_cache if lo <= len(w) <= hi]


# ═════════════════════════ Word Scramble ═════════════════════════
_SCR_RANGES = {"easy": (4, 5), "medium": (6, 7), "hard": (8, 10)}
_scramble_cache: dict[str, list[tuple[str, str, str]]] = {}  # diff -> (word, hint, category)


def _scramble_pool(diff: str, base: dict | None, valid: Iterable[str] | None) -> list[tuple[str, str, str]]:
    lo, hi = _SCR_RANGES[diff]
    pool: dict[str, tuple[str, str, str]] = {}
    for cat, (emoji, phrases, words) in D.SCRAMBLE_CATEGORIES.items():
        for w in words.split():
            if _is_word(w, lo, hi) and w not in pool:
                pool[w] = (w, f"{random.choice(phrases)} {emoji}", cat)
    for item in (base or {}).get(diff, []):
        try:
            w, hint = str(item[0]).lower(), str(item[1])
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
            continue
        if _is_word(w, 3, 12) and hint.strip():
            pool[w] = (w, hint, "curated")  # hand-written hints win
    for w in common_words(lo, hi):  # everyday words fill the rest of the pool
        if w not in pool:
            pool[w] = (w, f"An everyday word with {len(w)} letters, starting with {w[0].upper()}.", "common")
    rows = list(pool.values())
    if valid is not None:
        vs = valid if isinstance(valid, (set, frozenset)) else set(valid)
        filtered = [r for r in rows if r[0] in vs]
        if len(filtered) >= 40:
            rows = filtered
    return rows


def scramble_words(diff: str, count: int, base: dict | None = None, valid: Iterable[str] | None = None) -> list[tuple]:
    """Return `count` (word, hint) tuples. Local Scramble word generator."""
    if diff not in _SCR_RANGES:
        raise ValueError("Unknown Scramble difficulty")
    eng = get_engine()
    rows = _scramble_pool(diff, base, valid)
    good = []
    for r in rows:
        if r[0] not in r[1].lower() and len(set(r[0])) > 1:  # hint must not leak; no 'aaa'-style words
            good.append(r)
        else:
            eng.bad("scramble")
    count = min(count, len(good))  # never hand out a word twice in one game: return what exists
    picks = eng.pick(f"scramble:{diff}", good, n=count, key=lambda r: r[0], cat=lambda r: r[2], game="scramble")
    for _ in picks:
        eng.ok("scramble")
    return [(w, h) for w, h, _ in picks]


# ═════════════════════════ WordSeek ═════════════════════════


def _wordseek_pool(valid: Iterable[str] | None) -> list[str]:
    words = sorted(set(common_words(5, 5)))  # everyday five-letter words
    if len(words) < 100:
        words = sorted({w for w in D.WORDSEEK_ANSWERS.split() if _is_word(w, 5, 5)})
    if valid is not None:
        vs = valid if isinstance(valid, (set, frozenset)) else set(valid)
        filtered = [w for w in words if w in vs]  # answer must be a guessable word
        if len(filtered) >= 100:
            words = filtered
    return words


def wordseek_word(valid: Iterable[str] | None = None) -> str:
    eng = get_engine()
    pool = _wordseek_pool(valid)
    if not pool:
        eng.bad("wordseek")
        raise RuntimeError("No WordSeek answers available")
    w = eng.pick("wordseek", pool, key=str, game="wordseek")[0]
    eng.ok("wordseek")
    return w


_RARITY = "etaoinshrdlcumwfgypbvkjxqz"


def wordseek_hint(word: str, number: int) -> str:
    """Verified-by-construction structural hint #number (1-based). Never contains the word."""
    w = word.lower()
    vowels = sum(c in "aeiou" for c in w)
    rare = max(w, key=lambda c: _RARITY.index(c) if c in _RARITY else 0)
    steps = [
        f"It has {vowels} vowel{'s' if vowels != 1 else ''} and {len(w) - vowels} consonant{'s' if len(w) - vowels != 1 else ''}.",
        f"It contains the letter {rare.upper()}.",
        (
            "Its first letter is in the first half of the alphabet (A–M)."
            if w[0] <= "m"
            else "Its first letter is in the second half of the alphabet (N–Z)."
        ),
        f"The last letter is {w[-1].upper()}.",
        f"The first letter is {w[0].upper()}.",
        f"Letter {len(w) // 2 + 1} is {w[len(w) // 2].upper()}.",
    ]
    # Skip any template whose wording contains the answer ("first", "vowel", "letter" ...).
    start = (max(1, number) - 1) % len(steps)
    for k in range(len(steps)):
        candidate = steps[(start + k) % len(steps)]
        if w not in candidate.lower():
            return candidate
    for fallback in (
        f"It is {len(w)} characters long.",
        f"The number of letters is {len(w)}.",
        "Think about the clue again.",
    ):
        if w not in fallback.lower():
            return fallback
    return "Think about the clue again."


# ═════════════════════════ Word Describer ═════════════════════════


def _describer_pool() -> list[tuple[str, str]]:
    seen: dict[str, str] = {}
    for theme, blob in D.DESCRIBER_THEMES.items():
        for w in blob.split():
            label = w.replace("-", " ").strip()
            if len(label) >= D.DESCRIBER_MIN_LEN and re.fullmatch(r"[a-z]+( [a-z]+)?", label):
                seen.setdefault(label, theme)
    for _diff, entries in H.HUSH_ENTRIES.items():
        for e in entries:
            seen.setdefault(e["word"], "hush-" + e["category"].lower())
    return list(seen.items())


def describer_word() -> str:
    eng = get_engine()
    pool = _describer_pool()
    word, _ = eng.pick("describer", pool, key=lambda p: p[0], cat=lambda p: p[1], game="describer")[0]
    eng.ok("describer")
    return word


# ═════════════════════════ Word Hush ═════════════════════════
# Letter ranges used when the curated Hush list is unavailable.
HUSH_FALLBACK_LENGTHS = {"easy": (3, 5), "medium": (5, 8), "hard": (7, 12)}


_generated_hush: dict[str, list[dict]] = {}


def _generated_hush_entries(difficulty: str) -> list[dict]:
    """Word Hush entries made from everyday words, so the game has thousands of answers, not ~140."""
    if difficulty not in _generated_hush:
        lo, hi = HUSH_FALLBACK_LENGTHS[difficulty]
        _generated_hush[difficulty] = [
            {
                "word": w,
                "category": "Everyday word",
                "clues": [
                    f"It has {len(w)} letters.",
                    f"It starts with the letter {w[0].upper()}.",
                    f"It ends with the letter {w[-1].upper()}.",
                ],
            }
            for w in common_words(lo, hi)
        ]
    return _generated_hush[difficulty]


def hush_fallback_word(difficulty: str) -> str:
    """A common word for Word Hush when the curated entries cannot be used; still avoids recent picks."""
    lo, hi = HUSH_FALLBACK_LENGTHS[difficulty]
    pool = common_words(lo, hi)
    if not pool:
        raise RuntimeError("No common words available for Word Hush")
    return get_engine().pick(f"hush-fallback:{difficulty}", pool, key=str, game="hush")[0]


def _hush_valid(entry: dict) -> bool:
    w, clues = entry["word"], entry["clues"]
    if not re.fullmatch(r"[a-z]{3,12}", w) or len(clues) < 3:
        return False
    lowered = [c.lower() for c in clues]
    if any(w in c for c in lowered) or len(set(lowered)) != len(lowered):
        return False
    return all(5 <= len(c) <= 120 for c in clues)


def hush_puzzle(difficulty: str = "medium") -> tuple[str, list[str]]:
    if difficulty not in H.HUSH_ENTRIES:
        raise ValueError("Unknown Hush difficulty")
    eng = get_engine()
    entries = []
    for e in list(H.HUSH_ENTRIES[difficulty]) + _generated_hush_entries(difficulty):
        if _hush_valid(e):
            entries.append(e)
        else:
            eng.bad("hush")
    e = eng.pick(f"hush:{difficulty}", entries, key=lambda x: x["word"], cat=lambda x: x["category"], game="hush")[0]
    cat_clue = f"Category: {e['category']}."
    clues = list(e["clues"])
    # easy/medium open with the category; hard keeps it for later so the first clue is genuinely vague
    hints = [cat_clue] + clues if difficulty != "hard" else clues[:1] + [cat_clue] + clues[1:]
    eng.ok("hush")
    return e["word"], hints


# ═════════════════════════ Rapid Typing ═════════════════════════


def _gen_easy(rng: random.Random) -> str:
    tpl = rng.choice(T.TYPING_EASY)
    s = tpl.format(
        adj=rng.choice(T.TYPING_ADJ_SIMPLE), n=rng.choice(T.TYPING_EASY_NOUNS), v=rng.choice(T.TYPING_EASY_VERBS)
    )
    return _fix_articles(s).lower()


def _subject(rng: random.Random, klass: str) -> tuple[str, str]:
    nouns, preds = T.TYPING_CLASSES[klass]
    return f"{rng.choice(T.TYPING_ADJ_SIMPLE)} {rng.choice(nouns)}", rng.choice(preds)


def _gen_medium(rng: random.Random) -> str:
    klass = rng.choice(list(T.TYPING_CLASSES))
    subj, pred = _subject(rng, klass)
    opener = rng.choice(["The {s}", "That {s}", "Every {s}", "Our {s}", "Today the {s}", "Sometimes a {s}"])
    s = f"{opener.format(s=subj)} {pred}."
    s = _fix_articles(s)
    return s[0].upper() + s[1:]


def _gen_hard(rng: random.Random) -> str:
    k1 = rng.choice(list(T.TYPING_CLASSES))
    s1, p1 = _subject(rng, k1)
    opener = rng.choice(T.TYPING_HARD_OPENERS)
    if rng.random() < 0.5:
        tail = rng.choice(T.TYPING_HARD_TAILS)
    else:
        k2 = rng.choice(list(T.TYPING_CLASSES))
        s2, p2 = _subject(rng, k2)
        if s2 == s1:
            tail = rng.choice(T.TYPING_HARD_TAILS)
        else:
            tail = f"the {s2} {p2}"
    s = f"{opener} the {s1} {p1}, {tail}{rng.choice(T.TYPING_HARD_ENDINGS)}"
    s = _fix_articles(s)
    return s[0].upper() + s[1:]


_GEN = {"easy": _gen_easy, "medium": _gen_medium, "hard": _gen_hard}


def _norm_tokens(s: str) -> frozenset[str]:
    return frozenset(re.findall(r"[a-z]+", s.lower()))


def _near_dup(s: str, recent: list[str]) -> bool:
    a = _norm_tokens(s)
    for r in recent:
        b = _norm_tokens(r)
        if a and b and len(a & b) / len(a | b) >= 0.75:
            return True
    return False


def rapid_sentence(difficulty: str, base: dict | None = None, exclude: str | None = None) -> str:
    if difficulty not in _GEN:
        raise ValueError("Unknown Rapid Typing difficulty")
    eng = get_engine()
    bucket = f"rapid:{difficulty}"
    rng = random.Random()
    recent_long = set(eng.recent(bucket, 150))
    recent = eng.recent(bucket, 25)
    cands: dict[str, str] = {}
    for _ in range(60):
        if len(cands) >= 30:
            break
        s = _GEN[difficulty](rng)
        if validate_rapid(difficulty, s) and s != exclude and s not in recent_long and not _near_dup(s, recent):
            cands[s] = "generated"
        elif not validate_rapid(difficulty, s):
            eng.bad("rapid")
    curated = [s for s in (base or {}).get(difficulty, []) if validate_rapid(difficulty, s) and s != exclude]
    for s in rng.sample(curated, min(10, len(curated))):
        if s not in recent_long and not _near_dup(s, recent):
            cands[s] = "curated"
    items = list(cands)
    if not items:  # extreme edge: fall back to anything valid
        items = curated or [_GEN[difficulty](rng)]
    s = eng.pick(bucket, items, key=str, window_ratio=0.0001, game="rapid")[0]
    eng.ok("rapid")
    return s


# ═════════════════════════ /puzzle riddles ═════════════════════════


def _riddles() -> list[dict]:
    out, seen = [], set()
    for line in T.RIDDLE_RAW.strip().splitlines():
        parts = [p.strip() for p in line.split("|")]
        if len(parts) != 5 or parts[0] in seen:
            continue
        seen.add(parts[0])
        out.append({"answer": parts[0], "clues": parts[1:]})
    return out


_SHELLS = [
    "I {a}. I {b}. I {c}. What am I?",
    "I {a}, and I {b}. I also {c}. What am I?",
    "Riddle me this: I {a}, I {b}, and I {c}. What am I?",
]


def riddle_puzzle() -> tuple[str, str]:
    eng = get_engine()
    pool = []
    for r in _riddles():
        if len(set(r["clues"])) == 4 and not any(r["answer"] in c.lower() for c in r["clues"]):
            pool.append(r)
        else:
            eng.bad("riddle")
    r = eng.pick("riddle", pool, key=lambda x: x["answer"], game="riddle")[0]
    rng = random.Random()
    a, b, c = rng.sample(r["clues"], 3)
    q = rng.choice(_SHELLS).format(a=a, b=b, c=c)
    if len(q) > 350 or r["answer"].lower() in q.lower():
        eng.bad("riddle")
        raise ValueError("Generated riddle failed validation")
    eng.ok("riddle")
    return q, r["answer"].title()


# ═════════════════════════ repetition measurement ═════════════════════════


def repetition_rate(sequence: list[str], window: int) -> float:
    """Share of items that already appeared within the previous `window` items."""
    if not sequence:
        return 0.0
    reps = sum(1 for i, x in enumerate(sequence) if x in sequence[max(0, i - window) : i])
    return reps / len(sequence)


def configure_store(get, set_) -> None:
    """Connect game history to the store. Called once at startup by mikasa_parts.main_database."""
    global _store_get, _store_set
    _store_get, _store_set = get, set_
    if _engine is not None:
        _engine.reload()
