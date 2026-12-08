"""Group claim reward.

Part of bot/mikasa_parts/callbacks_fun_meters/ (one of several parts)."""

import asyncio
import logging

from aiogram.filters import Command
from aiogram.types import Message

from .. import boot_config
from .. import style
from .. import store
from .. import bits_storage
from . import fun_meters


# ════════════════════════════════════════════════════════════
#  /claim — 10k $Bits once per group (groups with 50+ members)
# ════════════════════════════════════════════════════════════
CLAIM_REWARD = 10_000
CLAIM_MIN_MEMBERS = 50
claimed_groups: set[int] = set()
_claim_lock = asyncio.Lock()


def _load_claims() -> None:
    try:
        claimed_groups.update(int(x) for x in (store.get("claimed_groups") or []))
    except (OSError, ValueError, TypeError):
        logging.warning("Could not load claimed groups", exc_info=True)


def _save_claims() -> None:
    store.set("claimed_groups", sorted(claimed_groups))


async def _claim_reply(message: Message, text: str) -> None:
    """Claim replies are shown inside a blockquote."""
    await fun_meters._fun_reply(message, f"<blockquote>{text}</blockquote>")


@boot_config.dp.message(Command("claim", ignore_mention=False))
async def cmd_claim(message: Message):
    user = message.from_user
    if user is None:
        return
    if message.chat.type not in ("group", "supergroup"):
        return await _claim_reply(message, "💰 /claim works in groups. Add Mikasa to a group with 50+ members.")
    chat_id = int(message.chat.id)
    async with _claim_lock:
        if chat_id in claimed_groups:
            return await _claim_reply(message, "💰 This group has already claimed its reward.")
        try:
            members = await boot_config.bot.get_chat_member_count(chat_id)
        except Exception:
            logging.warning("Could not read member count for %s", chat_id, exc_info=True)
            return await _claim_reply(message, style.note("⚠️", style.reply_line("technical")))
        if members < CLAIM_MIN_MEMBERS:
            return await _claim_reply(
                message,
                fun_meters._fun_card(
                    "love",
                    "NOT YET",
                    [
                        f"This group has <b>{members}</b> members.",
                        f"Claiming needs at least <b>{CLAIM_MIN_MEMBERS}</b>.",
                    ],
                ),
            )
        async with bits_storage.bits_config.bits_lock:
            data = bits_storage.bits_io._load_bits()
            profile = bits_storage.bits_io._bits_profile(data, user)
            profile["balance"] = bits_storage.bits_config._safe_int(profile.get("balance", 0)) + CLAIM_REWARD
            balance = bits_storage.bits_config._safe_int(profile.get("balance", 0))
            bits_storage.bits_io._save_bits(data)
        claimed_groups.add(chat_id)
        _save_claims()
    await _claim_reply(
        message,
        fun_meters._fun_card(
            "looks",
            "REWARD CLAIMED",
            [
                f"{fun_meters._fun_name(user)} got <b>+{CLAIM_REWARD:,}</b> $Bits",
                f"New balance: <b>{balance:,}</b> $Bits",
                "This group can't claim again.",
            ],
        ),
    )
