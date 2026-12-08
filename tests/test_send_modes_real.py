"""Checks the entity maths for send modes against the REAL aiogram library (fresh process).

Telegram counts entity offsets in UTF-16 units and the premium emoji ids must end up as custom_emoji
entities with the right offsets. The other tests stub aiogram, so this one runs the genuine types.
"""

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SNIPPET = r'''
import sys, types
ROOT = %(root)r
sys.path.insert(0, ROOT)

# Only the store is replaced; send_mode itself and aiogram's types are the real ones.
store = types.ModuleType("bot.mikasa_parts.store")
store.get = lambda key: None
store.set = lambda key, value: None
bot_pkg = types.ModuleType("bot"); bot_pkg.__path__ = [ROOT + "/bot"]
parts = types.ModuleType("bot.mikasa_parts"); parts.__path__ = [ROOT + "/bot/mikasa_parts"]
parts.store = store
bm = types.ModuleType("bot.mikasa_parts.broadcast_massmod"); bm.__path__ = [ROOT + "/bot/mikasa_parts/broadcast_massmod"]
sys.modules.update({"bot": bot_pkg, "bot.mikasa_parts": parts, "bot.mikasa_parts.store": store,
                    "bot.mikasa_parts.broadcast_massmod": bm})

from aiogram.types import MessageEntity, User
from bot.mikasa_parts.broadcast_massmod import send_mode as sm

ID = "6262292106908278372"

# 1) a token becomes the placeholder plus a custom_emoji entity
text, ents, changed = sm.swap_emoji_ids("hi [%%s] there" %% ID)
assert changed and text == "hi " + sm.PREMIUM_PLACEHOLDER + " there", text
custom = [e for e in ents if e.type == "custom_emoji"]
assert len(custom) == 1 and custom[0].custom_emoji_id == ID
assert (custom[0].offset, custom[0].length) == (3, 1), (custom[0].offset, custom[0].length)

# 2) formatting after a token (with an emoji before it, which is 2 UTF-16 units) still covers the same word
src = "🔥 [%%s] bold text" %% ID
bold = MessageEntity(type="bold", offset=sm._u16("🔥 [%%s] " %% ID), length=4)
new_text, ents, _ = sm.swap_emoji_ids(src, [bold])
out = [e for e in ents if e.type == "bold"][0]
units = new_text.encode("utf-16-le")
covered = units[out.offset * 2 : (out.offset + out.length) * 2].decode("utf-16-le")
assert covered == "bold", covered

# 3) formatting that spans the token grows to include the placeholder
span = MessageEntity(type="italic", offset=0, length=sm._u16("a [%%s] b" %% ID))
new_text, ents, _ = sm.swap_emoji_ids("a [%%s] b" %% ID, [span])
it = [e for e in ents if e.type == "italic"][0]
assert (it.offset, it.length) == (0, sm._u16(new_text)), (it.offset, it.length)

# 4) two tokens, offsets stay right for both
new_text, ents, _ = sm.swap_emoji_ids("[%%s]x[%%s]" %% (ID, ID))
positions = sorted(e.offset for e in ents if e.type == "custom_emoji")
assert positions == [0, 2], positions

# 5) the sender tag is the exact display name, as a clickable mention
user = User(id=555, is_bot=False, first_name="Dazai", last_name="Osamu")
joined = sm.with_sender("Hello", [], user)
text, ents = joined
assert text == "Hello\n~ Dazai Osamu", repr(text)
mention = ents[-1]
assert mention.type == "text_mention" and mention.user.id == 555
assert (mention.offset, mention.length) == (6, sm._u16("~ Dazai Osamu")), (mention.offset, mention.length)
assert sm.with_sender("", [], user)[0] == "~ Dazai Osamu"

# 6) too long for the caption limit → None (the name is then sent on its own)
assert sm.with_sender("x" * 1020, [], user, limit=sm.CAPTION_MAX) is None

# 7) the emoji id in a button label becomes the icon, and leaves a clean label
label, icon = sm.split_button_icon("Shop [%%s]" %% ID)
assert (label, icon) == ("Shop", ID), (label, icon)
label, icon = sm.split_button_icon("[%%s]" %% ID)
assert (label, icon) == (sm.PREMIUM_PLACEHOLDER, ID), (label, icon)
assert sm.split_button_icon("Plain 12345") == ("Plain 12345", None)

# 9) an emoji typed before the id stays as the visible fallback; the premium emoji sits over it
text, ents, _ = sm.swap_emoji_ids("🔥 [%%s] go" %% ID)
assert text == "🔥 go", repr(text)
custom = [e for e in ents if e.type == "custom_emoji"]
assert len(custom) == 1 and (custom[0].offset, custom[0].length) == (0, 2), [(e.offset, e.length) for e in custom]

# 8) a short number in brackets is not an emoji id
assert sm.swap_emoji_ids("order [12345]")[2] is False

print("ok")
''' 


class SendModeRealAiogramTests(unittest.TestCase):
    def test_entity_offsets_and_premium_emoji_with_real_aiogram(self):
        code = SNIPPET % {"root": str(ROOT)}
        result = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        self.assertEqual(result.stdout.strip().splitlines()[-1], "ok")


if __name__ == "__main__":
    unittest.main()
