"""Leaderboard view, bits actions, dart, dice, balance and id.

Part of bot/mikasa_parts/callbacks_fun_meters/ (one of several parts)."""

import logging

import asyncio
import html
import time

from aiogram import F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, FSInputFile

from .. import boot_config
from .. import bits_storage
from .. import members_settings_admin
from .. import keyboards_assets_start
from ..lazy import LazyModule

scramble_wordseek = LazyModule("bot.mikasa_parts", "scramble_wordseek")
chat_party_games = LazyModule("bot.mikasa_parts", "chat_party_games")


@boot_config.dp.callback_query(F.data.startswith("lb:"))
async def cb_leaderboard_view(call: CallbackQuery):
    if call.message is None or call.from_user is None:
        return await call.answer()
    parts = (call.data or "").split(":")
    if parts[:2] == ["lb", "categories"]:
        await call.answer()
        return await keyboards_assets_start.leaderboard_card._show_leaderboard_categories(call)
    category, scope = "money", "global"
    if len(parts) >= 2 and parts[1] in bits_storage.leaderboard.LB_METRICS:
        category = parts[1]
        if len(parts) >= 3 and parts[2] in {"global", "group"}:
            scope = parts[2]
    elif parts[:2] != ["lb", "categories"]:
        return await call.answer("Invalid leaderboard option.", show_alert=True)
    if scope == "group" and call.message.chat.type not in {"group", "supergroup"}:
        return await call.answer("The group leaderboard is available when used inside a group.", show_alert=True)
    await call.answer()
    await keyboards_assets_start.leaderboard_card._lb_render(call, category, scope)


@boot_config.dp.callback_query(F.data.in_({"bits_shop", "bits_leaderboard", "bits_balance"}))
async def cb_bits_action(call: CallbackQuery):
    await call.answer()
    if call.message is None:
        return
    if call.data == "bits_shop":
        return await call.message.answer_photo(
            photo=FSInputFile(str(keyboards_assets_start.assets_welcome.SHOP_IMAGE)),
            caption=bits_storage.leaderboard._shop_text(),
            parse_mode="HTML",
        )
    if call.data == "bits_leaderboard":
        await keyboards_assets_start.leaderboard_card._show_leaderboard_categories(call)
        return
    if call.from_user is None:
        return
    async with bits_storage.bits_config.bits_lock:
        data = bits_storage.bits_io._load_bits()
        profile = bits_storage.bits_io._bits_profile(data, call.from_user)
        bits_storage.bits_io._save_bits(data)
        _, ranks, _ = bits_storage.profiles_ids._overall_rankings(data)
    rank = ranks.get(call.from_user.id, {}).get("overall")
    await call.message.answer(
        bits_storage.profiles_ids._balance_profile_text(profile, rank, call.from_user.id),
        parse_mode="HTML",
    )


# ════════════════════════════════════════════════════════════
#  DART BITS — persistent virtual economy
# ════════════════════════════════════════════════════════════


@boot_config.dp.message(Command("dart", ignore_mention=False))
async def cmd_dart(message: Message):
    if (
        message.chat.id in chat_party_games.rapid_typing.active_rapidtyping
        or message.chat.id in scramble_wordseek.describe_game.active_describer
    ):
        return await message.reply("Finish Rapid Typing with /stop before starting another game~ ⚠️")
    user = message.from_user
    if user is None:
        return
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdigit():
        return await message.reply(
            members_settings_admin.admin_rights._styled_usage("/dart", "<amount>"), parse_mode="HTML"
        )
    bet = int(parts[1])
    if bet <= 0:
        return await message.reply("⚠️ Bet must be greater than zero.")

    user_lock = bits_storage.bits_config.dart_user_locks.setdefault(user.id, asyncio.Lock())
    async with user_lock:
        now = time.time()
        async with bits_storage.bits_config.bits_lock:
            data = bits_storage.bits_io._load_bits()
            profile = bits_storage.bits_io._bits_profile(data, user)
            if bet > profile["balance"]:
                bits_storage.bits_io._save_bits(data)
                return await message.reply(
                    f"⚠️ You have <code>{profile['balance']} $Bits</code>.",
                    parse_mode="HTML",
                )
            wait = bits_storage.bits_config.DART_COOLDOWN_SECONDS - (now - float(profile.get("last_dart", 0)))
            if wait > 0:
                return await message.reply(f"⏳ Wait {int(wait) + 1}s before your next throw~")
            profile["balance"] -= bet
            bits_storage.bits_io._save_bits(data)

        try:
            dart_message = await boot_config.bot.send_dice(message.chat.id, emoji="🎯")
            value = dart_message.dice.value
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
            async with bits_storage.bits_config.bits_lock:
                data = bits_storage.bits_io._load_bits()
                profile = bits_storage.bits_io._bits_profile(data, user)
                profile["balance"] += bet
                bits_storage.bits_io._save_bits(data)
            return await message.reply("😣 Dart throw failed; your bet was returned.")

        # The cooldown starts when Telegram accepts the actual throw.
        thrown_at = time.time()
        async with bits_storage.bits_config.bits_lock:
            data = bits_storage.bits_io._load_bits()
            profile = bits_storage.bits_io._bits_profile(data, user)
            profile["last_dart"] = thrown_at
            bits_storage.bits_io._save_bits(data)

        await asyncio.sleep(3)
        async with bits_storage.bits_config.bits_lock:
            data = bits_storage.bits_io._load_bits()
            profile = bits_storage.bits_io._bits_profile(data, user)
            hit = value in {4, 5, 6}
            winnings = bet * 2 if hit else 0
            if winnings:
                profile["balance"] += winnings
                profile["dart_wins"] = bits_storage.bits_config._safe_int(profile.get("dart_wins", 0)) + 1
            levels_gained = bits_storage.bits_io._award_xp(profile, 10)
            level_line = f"\n🎉 Level Up! Level {profile['level']}" if levels_gained else ""
            balance = profile["balance"]
            bits_storage.bits_io._save_bits(data)

        if hit:
            player_username = f"@{user.username}" if user.username else user.full_name
            result = (
                f"🎯 <b>{html.escape(player_username)} HIT A BULLSEYE!</b>\n\n"
                f"Incredible aim! You won <b>+{winnings:,} $Bits!</b> 💰\n\n"
                "━━━━━━━━━━━━━━━━━━\n"
                f"┊ 🎯 Reward ┊ +{winnings:,} $Bits\n"
                f"┊ ⭐ XP ┊ +10{level_line}\n"
                f"┊ 💰 New Balance ┊ {balance:,} $Bits\n"
                "━━━━━━━━━━━━━━━━━━"
            )
        else:
            player_username = f"@{user.username}" if user.username else user.full_name
            result = (
                f"💨 <b>{html.escape(player_username)} MISSED THE TARGET!</b>\n\n"
                f"Oof! That dart went wild! You lost <b>{bet:,} $Bits.</b> 💸\n\n"
                "━━━━━━━━━━━━━━━━━━\n"
                f"┊ 💸 Loss ┊ -{bet:,} $Bits\n"
                f"┊ ⭐ XP ┊ +10{level_line}\n"
                f"┊ 💰 New Balance ┊ {balance:,} $Bits\n"
                "━━━━━━━━━━━━━━━━━━"
            )
        await message.reply(result, parse_mode="HTML")


async def _roll_dice_bet(
    chat_id: int,
    user,
    bet: int,
    pick: str,
    *,
    message: Message,
):
    if pick not in {"o", "e"}:
        return

    pick_even = pick == "e"
    user_lock = bits_storage.bits_config.dart_user_locks.setdefault(user.id, asyncio.Lock())
    async with user_lock:
        now = time.time()
        wait = bits_storage.bits_config.DART_COOLDOWN_SECONDS - (
            now - bits_storage.bits_config.dice_last_roll.get(user.id, 0)
        )
        if wait > 0:
            wait_text = f"Wait {int(wait) + 1}s before your next roll."
            return await message.reply(wait_text)

        async with bits_storage.bits_config.bits_lock:
            data = bits_storage.bits_io._load_bits()
            profile = bits_storage.bits_io._bits_profile(data, user)
            if bet > profile["balance"]:
                bits_storage.bits_io._save_bits(data)
                return await message.reply(
                    f"⚠️ You have <code>{profile['balance']} $Bits</code>.",
                    parse_mode="HTML",
                )
            profile["balance"] -= bet
            bits_storage.bits_io._save_bits(data)

        try:
            dice_message = await boot_config.bot.send_dice(chat_id, emoji="🎲")
            value = dice_message.dice.value
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
            async with bits_storage.bits_config.bits_lock:
                data = bits_storage.bits_io._load_bits()
                profile = bits_storage.bits_io._bits_profile(data, user)
                profile["balance"] += bet
                bits_storage.bits_io._save_bits(data)
            return await message.reply("😣 Dice roll failed; your bet was returned.")

        bits_storage.bits_config.dice_last_roll[user.id] = time.time()
        await asyncio.sleep(3)

        won = (value % 2 == 0) == pick_even
        async with bits_storage.bits_config.bits_lock:
            data = bits_storage.bits_io._load_bits()
            profile = bits_storage.bits_io._bits_profile(data, user)
            if won:
                profile["balance"] += bet * 2
            levels_gained = bits_storage.bits_io._award_xp(profile, 10)
            level_line = f"\n🎉 Level Up! Level {profile['level']}" if levels_gained else ""
            balance = profile["balance"]
            bits_storage.bits_io._save_bits(data)

        name = html.escape(f"@{user.username}" if user.username else user.full_name)
        landed = "AN EVEN NUMBER" if value % 2 == 0 else "AN ODD NUMBER"
        result = (
            f"🎲 <b>DICE LANDED ON {landed}!</b>\n\n"
            f"{'Perfect prediction' if won else 'Wrong prediction'}, {name}! "
            f"{'You won <b>+' + format(bet, ',') + ' $Bits!</b> 💰' if won else 'You lost <b>' + format(bet, ',') + ' $Bits.</b> 💸'}\n\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"┊ {'💰 Reward' if won else '💸 Loss'} ┊ {'+' if won else '-'}{bet:,} $Bits\n"
            f"┊ ⭐ XP ┊ +10{level_line}\n"
            f"┊ 💵 New Balance ┊ {balance:,} $Bits\n━━━━━━━━━━━━━━━━━━"
        )
        await members_settings_admin.admin_rights._reply_to(message, result, parse_mode="HTML")


@boot_config.dp.message(Command("dice", ignore_mention=False))
async def cmd_dice(message: Message):
    if message.chat.id in scramble_wordseek.describe_game.active_describer:
        return await message.reply("Finish WordDescriber with /stop before starting another game~ ⚠️")
    if (
        message.chat.id in chat_party_games.rapid_typing.active_rapidtyping
        or message.chat.id in scramble_wordseek.describe_game.active_describer
    ):
        return await message.reply("Finish Rapid Typing with /stop before starting another game~ ⚠️")
    user = message.from_user
    if user is None:
        return
    parts = (message.text or "").split()
    usage = (
        "<blockquote>📌 <b>ᴜꜱᴀɢᴇ</b>\n"
        "<code>/dice &lt;bits&gt; &lt;e|o&gt;</code> "
        "(example: <code>/dice 99 e</code>)</blockquote>"
    )
    if len(parts) != 3 or parts[2].casefold() not in {"e", "o"}:
        return await message.reply(usage, parse_mode="HTML")
    amount_text = parts[1]
    requested_pick = parts[2].casefold()
    if not amount_text.isdecimal() or int(amount_text) <= 0:
        return await message.reply("⚠️ Bet must be a whole number greater than zero.")
    bet = int(amount_text)
    return await _roll_dice_bet(
        message.chat.id,
        user,
        bet,
        requested_pick,
        message=message,
    )


@boot_config.dp.message(Command("bal", "balance", ignore_mention=False))
async def cmd_balance(message: Message):
    if message.from_user is None:
        return
    async with bits_storage.bits_config.bits_lock:
        data = bits_storage.bits_io._load_bits()
        profile = bits_storage.bits_io._bits_profile(data, message.from_user)
        bits_storage.bits_io._save_bits(data)
        _, ranks, _ = bits_storage.profiles_ids._overall_rankings(data)
    rank = ranks.get(message.from_user.id, {}).get("overall")
    await message.reply(
        bits_storage.profiles_ids._balance_profile_text(profile, rank, message.from_user.id),
        parse_mode="HTML",
    )


@boot_config.dp.message(Command("detail", ignore_mention=False))
async def cmd_detail(message: Message):
    parts = (message.text or "").strip().split(maxsplit=1)
    args = parts[1] if len(parts) > 1 else ""
    targets, unresolved = await bits_storage.profiles_ids._resolve_id_targets(message, args)
    blocks = []
    for target in targets:
        if target["kind"] not in {"User", "Bot"}:
            blocks.append(f"<b>{html.escape(target['kind'])} is not a user account.</b>")
            continue
        names, usernames = bits_storage.profiles_ids._member_history(
            int(target["id"]),
            str(target.get("name") or "Unknown"),
            target.get("username"),
        )
        name_lines = "\n".join(f"• {html.escape(value)}" for value in names[-30:]) or "• —"
        username_lines = "\n".join(f"• @{html.escape(value)}" for value in usernames[-30:]) or "• —"
        clickable_name = members_settings_admin.mentions_members.make_mention(
            int(target["id"]), str(target.get("name") or "Unknown")
        )
        blocks.append(
            f"{clickable_name}'s ({int(target['id'])}) Hɪꜱᴛᴏʀʏ\n"
            "________________________\n\n"
            f"Fᴜʟʟ Nᴀᴍᴇꜱ:\n{name_lines}\n\n"
            "-----------\n\n"
            f"Uꜱᴇʀɴᴀᴍᴇꜱ:\n{username_lines}"
        )
    if unresolved:
        blocks.append(
            "Could not resolve: "
            + ", ".join(html.escape(item) for item in unresolved)
            + ". Reply to their message or mention an account the bot can access."
        )
    await message.reply(
        "\n\n".join(blocks) or "No account found.",
        parse_mode="HTML",
    )


@boot_config.dp.message(Command("id", ignore_mention=False))
async def cmd_id(message: Message):
    parts = (message.text or "").strip().split(maxsplit=1)
    args = parts[1] if len(parts) > 1 else ""
    if not args and message.reply_to_message is None:
        blocks = []
        if message.from_user is not None:
            blocks.append(
                bits_storage.profiles_ids._id_result_text(
                    bits_storage.profiles_ids._identity_from_user(message.from_user)
                )
            )
        blocks.append(f"<b>Chat</b>\nID: <code>{int(message.chat.id)}</code>")
        return await message.reply("\n\n".join(blocks), parse_mode="HTML")

    targets, unresolved = await bits_storage.profiles_ids._resolve_id_targets(message, args)
    blocks = [bits_storage.profiles_ids._id_result_text(target) for target in targets]
    if unresolved:
        blocks.append(
            "Could not resolve: "
            + ", ".join(html.escape(item) for item in unresolved)
            + ". Reply to a message or mention an account the bot can access."
        )
    await message.reply(
        "\n\n".join(blocks) or "No account found.",
        parse_mode="HTML",
    )
