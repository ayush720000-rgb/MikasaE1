"""Daily reward, protect, kill, steal, revive and action targets.

Part of bot/mikasa_parts/economy_chain_actions/ (one of several parts)."""

import logging
import random
import re
import time

from aiogram.filters import Command
from aiogram.types import Message

from .. import boot_config
from .. import bits_storage
from . import econ_core
from . import econ_menu


@boot_config.dp.message(Command("daily", ignore_mention=False))
async def cmd_daily(message: Message):
    user = message.from_user
    if user is None:
        return
    now = time.time()
    response = ""
    async with bits_storage.bits_config.bits_lock:
        data = bits_storage.bits_io._load_bits()
        profile = bits_storage.bits_io._bits_profile(data, user)
        elapsed = now - float(profile.get("last_daily", 0) or 0)
        wait = bits_storage.bits_config.DAILY_COOLDOWN_SECONDS - elapsed
        if wait > 0:
            response = f"⏳ Your next daily reward is available in <b>{econ_menu._format_remaining(wait)}</b>."
        else:
            profile["last_daily"] = now
            profile["balance"] = (
                bits_storage.bits_config._safe_int(profile.get("balance", 0)) + bits_storage.bits_config.DAILY_REWARD
            )
            bits_storage.bits_io._award_xp(
                profile, bits_storage.bits_io._xp_for_value(bits_storage.bits_config.DAILY_REWARD)
            )
            response = (
                f"🎁 Daily reward claimed: <code>+{bits_storage.bits_config.DAILY_REWARD} $Bits</code>\n"
                f"Wallet: <code>{profile['balance']} $Bits</code>. Come back in 24 hours~"
            )
        bits_storage.bits_io._save_bits(data)
    await message.reply(response, parse_mode="HTML")


INVALID_AMOUNT = "❌ ᴘʟᴇᴀsᴇ ᴇɴᴛᴇʀ ᴀ ᴠᴀʟɪᴅ ᴀᴍᴏᴜɴᴛ!"


@boot_config.dp.message(Command("protect", ignore_mention=False))
async def cmd_protect(message: Message):
    user = message.from_user
    if user is None:
        return
    args = econ_core._command_argument_tokens(message)
    requested_hours = bits_storage.bits_config.PROTECTION_HOURS
    if args:
        if len(args) != 1:
            return await message.reply(
                "❌ Usage: <code>/protect 10h</code> or <code>/protect 1d</code> (maximum 24h).", parse_mode="HTML"
            )
        match = re.fullmatch(r"(\d+)(h|d)", args[0].casefold())
        if not match:
            return await message.reply(
                "❌ Usage: <code>/protect 10h</code> or <code>/protect 1d</code> (maximum 24h).", parse_mode="HTML"
            )
        amount, unit = int(match.group(1)), match.group(2)
        requested_hours = amount * (24 if unit == "d" else 1)
        if amount <= 0 or requested_hours > 24:
            return await message.reply("❌ Protection must be between 1 and 24 whole hours.")
    protection_cost = requested_hours * bits_storage.bits_config.PROTECTION_COST_PER_HOUR
    now = time.time()
    response = None
    async with bits_storage.bits_config.bits_lock:
        data = bits_storage.bits_io._load_bits()
        if econ_core._economy_action_seen(data, message, "protect"):
            return
        profile = bits_storage.bits_io._bits_profile(data, user)
        protected_until = bits_storage.chain_turns._safe_float(profile.get("protected_until", 0))
        remaining = protected_until - now
        if profile.get("dead"):
            response = "💀 ʏᴏᴜ ᴀʀᴇ ᴅᴇᴀᴅ! ʏᴏᴜ ᴍᴜsᴛ ʙᴇ ʀᴇᴠɪᴠᴇᴅ ꜰɪʀsᴛ!"
        elif remaining > 0:
            response = (
                f"🛡 ʏᴏᴜ ᴀʟʀᴇᴀᴅʏ ʜᴀᴠᴇ ᴀᴄᴛɪᴠᴇ ᴘʀᴏᴛᴇᴄᴛɪᴏɴ!\n\n⏳ ᴛɪᴍᴇ ʀᴇᴍᴀɪɴɪɴɢ ┊ {econ_menu._format_remaining(remaining)}"
            )
        else:
            balance = max(0, bits_storage.bits_config._safe_int(profile.get("balance", 0)))
            if balance < protection_cost:
                response = (
                    "💸 ʏᴏᴜ ᴅᴏɴ'ᴛ ʜᴀᴠᴇ ᴇɴᴏᴜɢʜ ᴍᴏɴᴇʏ!\n\n"
                    f"💰 ʙᴀʟᴀɴᴄᴇ ┊ ${balance}\n\n"
                    f"🛡 ᴘʀᴏᴛᴇᴄᴛɪᴏɴ ᴄᴏsᴛ ┊ ${protection_cost}"
                )
            else:
                if not econ_core._record_economy_action(data, message, "protect"):
                    return
                profile["balance"] = balance - protection_cost
                profile["protected_until"] = now + requested_hours * 60 * 60
                bits_storage.bits_io._award_xp(profile, bits_storage.bits_io._xp_for_value(protection_cost))
                name = econ_core._player_label(user, profile)
                response = (
                    f"🛡 {name} ᴀᴄᴛɪᴠᴀᴛᴇᴅ ᴘʀᴏᴛᴇᴄᴛɪᴏɴ!\n\n"
                    f"💰 ᴄᴏsᴛ ┊ ${protection_cost}\n\n"
                    f"⏳ ᴅᴜʀᴀᴛɪᴏɴ ┊ {requested_hours} ʜᴏᴜʀs"
                )
        bits_storage.bits_io._save_bits(data)
    if response is not None:
        await message.reply(response, parse_mode="HTML")


@boot_config.dp.message(Command("kill", ignore_mention=False))
async def cmd_kill(message: Message):
    killer = message.from_user
    if killer is None:
        return
    target = econ_core._resolve_action_target(message)
    if target is None:
        return await message.reply(econ_core.MISSING_ACTION_TARGET)
    if getattr(target, "is_bot", False):
        if getattr(boot_config.bot, "id", None) == target.id:
            return await message.reply("🤖 ʏᴏᴜ ᴄᴀɴ'ᴛ ᴋɪʟʟ ᴍᴇ!")
        return await message.reply("🤖 ʏᴏᴜ ᴄᴀɴ'ᴛ ᴋɪʟʟ ᴀ ʙᴏᴛ!")
    if econ_core._is_unavailable_player(target):
        return await message.reply("⚠️ ᴛʜɪs ᴛᴀʀɢᴇᴛ ɪs ɴᴏᴛ ᴀ ᴠᴀʟɪᴅ ᴘʟᴀʏᴇʀ!")
    if target.id == killer.id:
        return await message.reply("❌ ʏᴏᴜ ᴄᴀɴ'ᴛ ᴋɪʟʟ ʏᴏᴜʀsᴇʟꜰ!")
    now = time.time()
    response = None
    async with bits_storage.bits_config.bits_lock:
        data = bits_storage.bits_io._load_bits()
        if econ_core._economy_action_seen(data, message, "kill"):
            return
        killer_profile = bits_storage.bits_io._bits_profile(data, killer)
        target_profile = bits_storage.bits_io._bits_profile(data, target)
        if killer_profile.get("dead"):
            response = "💀 ʏᴏᴜ ᴀʀᴇ ᴅᴇᴀᴅ! ʏᴏᴜ ᴍᴜsᴛ ʙᴇ ʀᴇᴠɪᴠᴇᴅ ꜰɪʀsᴛ!"
        elif target_profile.get("dead"):
            response = f"💀 {econ_core._player_label(target, target_profile)} ɪs ᴀʟʀᴇᴀᴅʏ ᴅᴇᴀᴅ!"
        elif bits_storage.chain_turns._safe_float(target_profile.get("protected_until", 0)) > now:
            remaining = bits_storage.chain_turns._safe_float(target_profile["protected_until"]) - now
            response = (
                f"🛡 {econ_core._player_label(target, target_profile)} ɪs ᴘʀᴏᴛᴇᴄᴛᴇᴅ!\n\n"
                f"⏳ ᴛɪᴍᴇ ʀᴇᴍᴀɪɴɪɴɢ ┊ {econ_menu._format_remaining(remaining)}"
            )
        else:
            if not econ_core._record_economy_action(data, message, "kill"):
                return
            reward = random.randint(bits_storage.bits_config.KILL_REWARD_MIN, bits_storage.bits_config.KILL_REWARD_MAX)
            killer_profile["kills"] = bits_storage.bits_config._safe_int(killer_profile.get("kills", 0)) + 1
            target_profile["deaths"] = bits_storage.bits_config._safe_int(target_profile.get("deaths", 0)) + 1
            target_profile["dead"] = True
            killer_profile["balance"] = (
                max(0, bits_storage.bits_config._safe_int(killer_profile.get("balance", 0))) + reward
            )
            levels_gained = bits_storage.bits_io._award_xp(killer_profile, 10)
            level_line = f"\n🎉 ʟᴇᴠᴇʟ ᴜᴘ ┊ {killer_profile['level']}" if levels_gained else ""
            response = (
                f"⚔️ {econ_core._player_label(killer, killer_profile)} ᴋɪʟʟᴇᴅ "
                f"{econ_core._player_label(target, target_profile)}!\n\n"
                f"💰 ᴍᴏɴᴇʏ ᴇᴀʀɴᴇᴅ ┊ ${reward}\n"
                f"⭐ +10 XP{level_line}"
            )
        bits_storage.bits_io._save_bits(data)
    if response is not None:
        await message.reply(response, parse_mode="HTML")


@boot_config.dp.message(Command("steal", "rob", ignore_mention=False))
async def cmd_steal(message: Message):
    thief = message.from_user
    if thief is None:
        return
    target = econ_core._resolve_action_target(message)
    if target is None:
        return await message.reply(econ_core.MISSING_ACTION_TARGET)
    if econ_core._is_unavailable_player(target):
        return await message.reply("🤖 ʏᴏᴜ ᴄᴀɴ'ᴛ sᴛᴇᴀʟ ꜰʀᴏᴍ ᴀ ʙᴏᴛ!")
    if target.id == thief.id:
        return await message.reply("❌ ʏᴏᴜ ᴄᴀɴ'ᴛ sᴛᴇᴀʟ ꜰʀᴏᴍ ʏᴏᴜʀsᴇʟꜰ!")
    tokens = econ_core._command_argument_tokens(message)
    if len(tokens) > 1:
        return await message.reply(INVALID_AMOUNT)
    requested = econ_core._parse_positive_integer(tokens[0]) if tokens else None
    if tokens and requested is None:
        return await message.reply(INVALID_AMOUNT)
    if requested is not None and requested > bits_storage.bits_config.STEAL_LIMIT:
        return await message.reply(INVALID_AMOUNT)
    try:
        membership = await boot_config.bot.get_chat_member(message.chat.id, target.id)
    except Exception as exc:
        logging.info("Could not verify steal target membership: %s", exc)
        return await message.reply("⚠️ ᴘʟᴇᴀsᴇ ᴍᴀᴋᴇ ᴍɪᴋᴀsᴀ ᴀ ɢʀᴏᴜᴘ ᴀᴅᴍɪɴ sᴏ ɪ ᴄᴀɴ ᴠᴇʀɪꜰʏ ᴛʜɪs ᴘʟᴀʏᴇʀ!")
    if membership.status not in {"member", "administrator", "creator", "restricted"}:
        return await message.reply("⚠️ ᴛʜɪs ᴘʟᴀʏᴇʀ ɪs ɴᴏ ʟᴏɴɢᴇʀ ᴀɴ ᴀᴄᴛɪᴠᴇ ᴍᴇᴍʙᴇʀ!")
    if membership.status == "restricted" and not getattr(membership, "is_member", True):
        return await message.reply("⚠️ ᴛʜɪs ᴘʟᴀʏᴇʀ ɪs ɴᴏ ʟᴏɴɢᴇʀ ᴀɴ ᴀᴄᴛɪᴠᴇ ᴍᴇᴍʙᴇʀ!")

    now = time.time()
    response = None
    async with bits_storage.bits_config.bits_lock:
        data = bits_storage.bits_io._load_bits()
        if econ_core._economy_action_seen(data, message, "steal"):
            return
        thief_profile = bits_storage.bits_io._bits_profile(data, thief)
        target_profile = bits_storage.bits_io._bits_profile(data, target)
        if thief_profile.get("dead"):
            response = "💀 ʏᴏᴜ ᴀʀᴇ ᴅᴇᴀᴅ! ʏᴏᴜ ᴍᴜsᴛ ʙᴇ ʀᴇᴠɪᴠᴇᴅ ꜰɪʀsᴛ!"
        elif target_profile.get("dead"):
            response = (
                f"💀 {econ_core._player_label(target, target_profile)} ɪs ᴅᴇᴀᴅ! ʏᴏᴜ ᴄᴀɴ'ᴛ sᴛᴇᴀʟ ꜰʀᴏᴍ ᴀ ᴅᴇᴀᴅ ᴘʟᴀʏᴇʀ!"
            )
        elif bits_storage.chain_turns._safe_float(target_profile.get("protected_until", 0)) > now:
            remaining = bits_storage.chain_turns._safe_float(target_profile["protected_until"]) - now
            response = (
                f"🛡 {econ_core._player_label(target, target_profile)} ɪs ᴘʀᴏᴛᴇᴄᴛᴇᴅ!\n\n"
                f"⏳ ᴛɪᴍᴇ ʀᴇᴍᴀɪɴɪɴɢ ┊ {econ_menu._format_remaining(remaining)}"
            )
        else:
            available = max(0, bits_storage.bits_config._safe_int(target_profile.get("balance", 0)))
            if available <= 0:
                response = "💸 ᴛʜɪs ᴘʟᴀʏᴇʀ ʜᴀs ɴᴏ ᴍᴏɴᴇʏ ᴛᴏ sᴛᴇᴀʟ!"
            elif requested is not None and requested > available:
                response = f"💸 ᴛʜɪs ᴘʟᴀʏᴇʀ ᴏɴʟʏ ʜᴀs ${available}!\n\n⚠️ ʏᴏᴜ ᴄᴀɴ'ᴛ sᴛᴇᴀʟ ᴍᴏʀᴇ ᴛʜᴀɴ ᴛʜᴇ ᴘʟᴀʏᴇʀ's ʙᴀʟᴀɴᴄᴇ!"
            else:
                amount = (
                    requested
                    if requested is not None
                    else random.randint(1, min(available, bits_storage.bits_config.STEAL_LIMIT))
                )
                # Record attempts before the random outcome so a duplicated Telegram
                # update cannot reroll a failed steal into a successful transaction.
                if not econ_core._record_economy_action(data, message, "steal"):
                    return
                tax = amount * bits_storage.bits_config.STEAL_TAX_PERCENT // 100
                payout = amount - tax
                target_profile["balance"] = available - amount
                thief_profile["balance"] = (
                    max(0, bits_storage.bits_config._safe_int(thief_profile.get("balance", 0))) + payout
                )
                levels_gained = bits_storage.bits_io._award_xp(thief_profile, 10)
                level_line = f"\n🎉 ʟᴇᴠᴇʟ ᴜᴘ ┊ {thief_profile['level']}" if levels_gained else ""
                response = (
                    f"🥷 {econ_core._player_label(thief, thief_profile)} sᴛᴏʟᴇ "
                    f"${amount} ꜰʀᴏᴍ {econ_core._player_label(target, target_profile)}\n\n"
                    f"💸 ᴛᴀx (10%) ┊ ${tax}\n\n"
                    f"💰 ʏᴏᴜ ɢᴏᴛ ┊ ${payout}\n"
                    f"⭐ +10 XP{level_line}"
                )
        bits_storage.bits_io._save_bits(data)
    if response is not None:
        await message.reply(response, parse_mode="HTML")


@boot_config.dp.message(Command("give", ignore_mention=False))
async def cmd_bits_give(message: Message):
    sender = message.from_user
    if sender is None:
        return
    receiver = econ_core._resolve_action_target(message)
    if receiver is None:
        return await message.reply(econ_core.MISSING_ACTION_TARGET)
    if getattr(receiver, "is_bot", False):
        return await message.reply("🤖 ʏᴏᴜ ᴄᴀɴ'ᴛ ɢɪᴠᴇ ᴍᴏɴᴇʏ ᴛᴏ ᴀ ʙᴏᴛ!")
    if econ_core._is_unavailable_player(receiver):
        return await message.reply("⚠️ ᴘʟᴇᴀsᴇ ᴄʜᴏᴏsᴇ ᴀ ᴠᴀʟɪᴅ ᴘʟᴀʏᴇʀ!")
    if receiver.id == sender.id:
        return await message.reply("❌ ʏᴏᴜ ᴄᴀɴ'ᴛ ɢɪᴠᴇ ᴍᴏɴᴇʏ ᴛᴏ ʏᴏᴜʀsᴇʟꜰ!")
    tokens = econ_core._command_argument_tokens(message)
    amount = econ_core._parse_positive_integer(tokens[0]) if len(tokens) == 1 else None
    if amount is None:
        return await message.reply(INVALID_AMOUNT)

    tax = amount * bits_storage.bits_config.STEAL_TAX_PERCENT // 100
    total_cost = amount + tax
    response = None
    async with bits_storage.bits_config.bits_lock:
        data = bits_storage.bits_io._load_bits()
        if econ_core._economy_action_seen(data, message, "give"):
            return
        sender_profile = bits_storage.bits_io._bits_profile(data, sender)
        receiver_profile = bits_storage.bits_io._bits_profile(data, receiver)
        balance = max(0, bits_storage.bits_config._safe_int(sender_profile.get("balance", 0)))
        if balance < total_cost:
            response = (
                f"💸 {econ_core._player_label(sender, sender_profile)}, "
                "ʏᴏᴜ ᴅᴏɴ'ᴛ ʜᴀᴠᴇ ᴇɴᴏᴜɢʜ ᴍᴏɴᴇʏ!\n\n"
                f"💰 ʏᴏᴜʀ ʙᴀʟᴀɴᴄᴇ ┊ ${balance}\n\n"
                f"💵 ᴀᴍᴏᴜɴᴛ ɴᴇᴇᴅᴇᴅ ┊ ${total_cost}"
            )
        else:
            if not econ_core._record_economy_action(data, message, "give"):
                return
            sender_profile["balance"] = balance - total_cost
            receiver_profile["balance"] = (
                max(0, bits_storage.bits_config._safe_int(receiver_profile.get("balance", 0))) + amount
            )
            bits_storage.bits_io._award_xp(sender_profile, bits_storage.bits_io._xp_for_value(total_cost))
            bits_storage.bits_io._award_xp(receiver_profile, bits_storage.bits_io._xp_for_value(amount))
            response = (
                f"🎁 {econ_core._player_label(sender, sender_profile)} ɢᴀᴠᴇ "
                f"${amount} ᴛᴏ {econ_core._player_label(receiver, receiver_profile)}\n\n"
                f"💸 ᴛᴀx (10%) ┊ ${tax}\n\n"
                f"💰 ʙᴀʟᴀɴᴄᴇ ʟᴇꜰᴛ ┊ ${sender_profile['balance']}"
            )
        bits_storage.bits_io._save_bits(data)
    if response is not None:
        await message.reply(response, parse_mode="HTML")


@boot_config.dp.message(Command("revive", ignore_mention=False))
async def cmd_revive(message: Message):
    payer = message.from_user
    if payer is None:
        return
    target = payer
    if message.reply_to_message is not None:
        target = message.reply_to_message.from_user
        if target is not None and getattr(target, "is_bot", False):
            return await message.reply("🤖 ʙᴏᴛs ᴄᴀɴɴᴏᴛ ʙᴇ ʀᴇᴠɪᴠᴇᴅ!")
        if econ_core._is_unavailable_player(target):
            return await message.reply("🤖 ʙᴏᴛs ᴄᴀɴɴᴏᴛ ʙᴇ ʀᴇᴠɪᴠᴇᴅ!")
    if target is None or econ_core._is_unavailable_player(target):
        return await message.reply("🤖 ʙᴏᴛs ᴄᴀɴɴᴏᴛ ʙᴇ ʀᴇᴠɪᴠᴇᴅ!")

    response = None
    async with bits_storage.bits_config.bits_lock:
        data = bits_storage.bits_io._load_bits()
        if econ_core._economy_action_seen(data, message, "revive"):
            return
        payer_profile = bits_storage.bits_io._bits_profile(data, payer)
        target_profile = bits_storage.bits_io._bits_profile(data, target)
        if payer.id != target.id and payer_profile.get("dead"):
            response = "💀 ʏᴏᴜ ᴀʀᴇ ᴅᴇᴀᴅ! ʏᴏᴜ ᴍᴜsᴛ ʙᴇ ʀᴇᴠɪᴠᴇᴅ ꜰɪʀsᴛ!"
        elif not target_profile.get("dead"):
            response = (
                "💚 ʏᴏᴜ ᴀʀᴇ ᴀʟʀᴇᴀᴅʏ ᴀʟɪᴠᴇ!"
                if payer.id == target.id
                else f"💚 {econ_core._player_label(target, target_profile)} ɪs ᴀʟʀᴇᴀᴅʏ ᴀʟɪᴠᴇ!"
            )
        elif (
            max(0, bits_storage.bits_config._safe_int(payer_profile.get("balance", 0)))
            < bits_storage.bits_config.REVIVE_COST
        ):
            balance = max(0, bits_storage.bits_config._safe_int(payer_profile.get("balance", 0)))
            response = (
                "💸 ʏᴏᴜ ᴅᴏɴ'ᴛ ʜᴀᴠᴇ ᴇɴᴏᴜɢʜ ᴍᴏɴᴇʏ!\n\n"
                f"💰 ʙᴀʟᴀɴᴄᴇ ┊ ${balance}\n\n"
                f"💚 ʀᴇᴠɪᴠᴇ ᴄᴏsᴛ ┊ ${bits_storage.bits_config.REVIVE_COST}"
            )
        else:
            if not econ_core._record_economy_action(data, message, "revive"):
                return
            payer_profile["balance"] = (
                max(0, bits_storage.bits_config._safe_int(payer_profile.get("balance", 0)))
                - bits_storage.bits_config.REVIVE_COST
            )
            target_profile["dead"] = False
            bits_storage.bits_io._award_xp(
                payer_profile, bits_storage.bits_io._xp_for_value(bits_storage.bits_config.REVIVE_COST)
            )
            if payer.id == target.id:
                response = (
                    f"💚 {econ_core._player_label(payer, payer_profile)} "
                    "ʜᴀs ʙᴇᴇɴ ʀᴇᴠɪᴠᴇᴅ!\n\n"
                    f"💰 ᴄᴏsᴛ ┊ ${bits_storage.bits_config.REVIVE_COST}"
                )
            else:
                response = (
                    f"💚 {econ_core._player_label(payer, payer_profile)} ʀᴇᴠɪᴠᴇᴅ "
                    f"{econ_core._player_label(target, target_profile)}!\n\n"
                    f"💰 ᴄᴏsᴛ ┊ ${bits_storage.bits_config.REVIVE_COST}"
                )
        bits_storage.bits_io._save_bits(data)
    if response is not None:
        await message.reply(response, parse_mode="HTML")
