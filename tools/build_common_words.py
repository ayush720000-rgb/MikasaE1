"""Build bot/data/common_words.txt: everyday English words for the word games.

Source: the `wordfreq` package (word frequencies) filtered against the CMU dictionary
(so every word is a real, pronounceable English word), with function words, names,
places and profanity removed. Run from the repository root:

    pip install wordfreq faker cmudict
    python tools/build_common_words.py

Words are 3 to 10 letters, one per line, most common first. The list is committed, so
the bot does not need these packages at runtime.
"""

import pathlib
import re

import cmudict
from faker.providers.address.en_GB import Provider as GB
from faker.providers.address.en_US import Provider as US
from faker.providers.person.en_US import Provider as PERSON
from wordfreq import top_n_list, zipf_frequency

MIN_ZIPF = 4.0  # common enough to be an everyday word
STOP = set(
    """
a an the and or but nor so yet for of in on at to from by with about as into onto upon over under
through between among against during before after above below up down out off again further then once here there
when where why how all any both each few more most other some such no not only own same than too very can will
just should would could may might must shall do does did doing done have has had having be is am are was were been
being it its i me my mine we us our ours you your yours he him his she her hers they them their theirs
this that these those who whom whose which what one two three four five six seven eight nine ten first second
last next also even still really much many every either neither because while if unless until though although
get got gets make made going go goes went come came let lets say said says see saw know knew think thought take
took want wants like yes okay ok hey hi oh yeah yep nope mr mrs ms dr gonna wanna im youre dont cant wont
""".split()
)
# Profanity: substrings catch inflected forms; exact words catch the rest.
PROFANE_SUBSTRINGS = ("fuck", "shit", "bitch", "cunt", "nigg", "fagg", "porn", "whore", "slut", "rape", "pedo")
# Exact-word list: the terms file, plus words that are fine in general but unwanted in a game.
TERMS_PATH = pathlib.Path(__file__).resolve().parent / "profanity_terms.txt"
PROFANE_WORDS = {line.strip() for line in TERMS_PATH.read_text().splitlines() if line and not line.startswith("#")}
PROFANE_WORDS |= {
    "pissed",
    "piss",
    "crap",
    "suck",
    "sucks",
    "sex",
    "sexy",
    "nude",
    "naked",
    "dick",
    "cock",
    "pussy",
    "ass",
    "anal",
    "gay",
    "retard",
    "kill",
    "dead",
    "death",
    "drug",
    "drugs",
    "gun",
    "guns",
    "bomb",
    "hell",
    "damn",
    "bastard",
}

EXCLUDE = {
    # place and person names the faker lists miss; add more here as they turn up
    "tokyo",
    "london",
    "hillary",
    "ken",
    "jerusalem",
    "yorkshire",
    "dallas",
    "birmingham",
    "asia",
    "instagram",
    # sensitive words kept out of a group game
    "suicide",
    "colored",
    # months and weekdays (proper nouns)
    "january",
    "february",
    "march",
    "april",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
    "dec",
    "jan",
    "feb",
    "aug",
    "sept",
    "oct",
    "nov",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
    # interjections and slang that read oddly as answers
    "tho",
    "hmm",
    "uh",
    "um",
    "ah",
    "eh",
    "ugh",
    "yo",
    "lol",
    "omg",
    "wow",
    "whoa",
    "gonna",
    "wanna",
    "ya",
}

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "bot" / "data" / "common_words.txt"


def _split(names):
    out = set()
    for n in names:
        out |= {x.casefold() for x in re.split(r"[\s'-]+", n) if x.isalpha()}
    return out


def build() -> list[str]:
    cmu = {w.casefold() for w in cmudict.words() if w.isascii() and w.isalpha()}
    names = set()
    for attr in ("first_names", "last_names", "first_names_male", "first_names_female"):
        names |= _split(getattr(PERSON, attr, []))
    places = set()
    for prov in (US, GB):
        for attr in ("cities", "states", "countries", "city_suffixes"):
            places |= _split(getattr(prov, attr, []) or [])
    words = []
    for w in top_n_list("en", 80000):  # already most common first
        if not re.fullmatch(r"[a-z]{3,10}", w) or w not in cmu:
            continue
        if w in STOP or w in PROFANE_WORDS or any(p in w for p in PROFANE_SUBSTRINGS):
            continue
        if w in names or w in places or w in EXCLUDE:
            continue
        if zipf_frequency(w, "en") < MIN_ZIPF:
            continue
        words.append(w)
    return words


if __name__ == "__main__":
    words = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(words) + "\n", encoding="utf-8")
    print(f"wrote {len(words)} words to {OUT}")
