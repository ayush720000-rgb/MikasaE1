"""Member list sync and couple picking.

Part of bot/mikasa_parts/members_settings_admin/ (one of several parts)."""

from typing import Any
import logging
import random
import time

from .. import boot_config
from .. import member_store
from ..lazy import LazyModule
from . import mod_target

mass_actions_members = LazyModule("bot.mikasa_parts", "mass_actions_members")


_mt_sync_at: dict[int, float] = {}
_mt_fail_at: dict[int, float] = {}
_mt_deleted_ids: dict[int, set[int]] = {}


async def _mtproto_sync(chat_id: int) -> bool:
    """Use API_ID/API_HASH (MTProto) to learn every member, bot and deleted account.

    Merges into seen_members / seen_bots. Returns True when a full list was fetched.
    Silently does nothing when MTProto is not configured or unavailable.
    """
    if not (boot_config.API_ID.isdigit() and boot_config.API_HASH):
        return False
    if time.monotonic() - _mt_sync_at.get(chat_id, -1e9) < 60:
        return True
    if time.monotonic() - _mt_fail_at.get(chat_id, -1e9) < 30:
        return False
    username = None
    try:
        username = (await boot_config.bot.get_chat(chat_id)).username
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
    users = await mass_actions_members.zombies_members._mtproto_members(chat_id, username)
    if users is None:
        _mt_fail_at[chat_id] = time.monotonic()
        return False
    _mt_sync_at[chat_id] = time.monotonic()
    if mass_actions_members.zombies_members._mt_is_user:
        pool = {}  # the user-account scan is the whole member list: it replaces what was stored
        boot_config.seen_members[chat_id] = pool
        member_store.mark_loaded(chat_id)
    else:
        await member_store.ensure(chat_id)  # a bot scan only adds to the stored list
        pool = boot_config.seen_members.setdefault(chat_id, {})
    bots_pool = mod_target.seen_bots.setdefault(chat_id, {})
    deleted = _mt_deleted_ids.setdefault(chat_id, set())
    deleted.clear()
    for u in users:
        name = " ".join(x for x in (u.first_name, u.last_name) if x)
        if getattr(u, "bot", False):
            bots_pool[u.id] = {"id": u.id, "name": name or "Bot", "username": u.username}
        elif getattr(u, "deleted", False):
            deleted.add(u.id)
        else:
            pool[u.id] = {"id": u.id, "name": name or "User", "username": u.username}
    # A user-account scan saw everyone, so people who left are removed. A bot scan only adds.
    await member_store.save_safe(chat_id, replace=mass_actions_members.zombies_members._mt_is_user)
    return True


async def fetch_valid_members(chat_id: int, *, scan: bool = False) -> list[dict]:
    """
    Return valid members for this chat.
    Sources (merged, deduped):
      1. seen_members pool — built from messages and join updates
      2. group admins from getChatAdministrators (always reachable)
    Bot API does not expose an all-members endpoint; this returns known users
    and current admins. Callers must check current membership before acting.
    """
    await member_store.ensure(chat_id)
    if scan:  # an MTProto scan (API_ID/API_HASH) only for an authorised mass action
        await _mtproto_sync(chat_id)
    pool: dict[int, dict] = dict(boot_config.seen_members.get(chat_id, {}))

    # Also pull current admins so the pool is never empty even in quiet groups
    try:
        admins = await boot_config.bot.get_chat_administrators(chat_id)
        for a in admins:
            u = a.user
            if u.is_bot:
                continue
            if mod_target._is_deleted_account(u) or not u.first_name:
                continue
            if u.id not in pool:
                pool[u.id] = {
                    "id": u.id,
                    "name": u.full_name or u.first_name,
                    "username": u.username,
                }
    except Exception as e:
        logging.warning(f"Could not fetch admins for {chat_id}: {e}")

    return list(pool.values())


async def get_group_members(chat_id: int, *, scan: bool = False) -> list[Any]:
    """Resolve known Bot API users and current admins to current memberships."""
    await member_store.ensure(chat_id)
    if scan:  # an MTProto scan (API_ID/API_HASH) only for an authorised mass action
        await _mtproto_sync(chat_id)
    pool: dict[int, dict] = dict(boot_config.seen_members.get(chat_id, {}))
    pool.update(mod_target.seen_bots.get(chat_id, {}))

    try:
        admins = await boot_config.bot.get_chat_administrators(chat_id)
        for admin in admins:
            user = admin.user
            if not user.is_bot and not mod_target._is_deleted_account(user):
                pool[user.id] = {
                    "id": user.id,
                    "name": user.full_name or user.first_name,
                    "username": user.username,
                }
    except Exception as e:
        logging.warning("Could not add administrators to member list: %s", e)

    members: list[Any] = []
    for member_id in pool:
        try:
            member = await boot_config.bot.get_chat_member(chat_id, member_id)
            if member.status in {"member", "restricted", "administrator", "creator"} and not (
                member.status == "restricted" and not getattr(member, "is_member", True)
            ):
                members.append(member)
        except Exception as e:
            logging.debug("Could not resolve tracked member %s: %s", member_id, e)
    return members


async def pick_couple(chat_id: int) -> tuple[dict, dict] | None:
    """
    Pick two distinct valid members from the group.
    Returns (member1, member2) or None if not enough members.
    """
    candidates = await fetch_valid_members(chat_id)
    random.shuffle(candidates)
    valid: list[dict] = []
    for candidate in candidates:
        try:
            member = await boot_config.bot.get_chat_member(chat_id, candidate["id"])
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
            continue
        if member.status not in {"member", "restricted", "administrator", "creator"} or mod_target._is_deleted_account(
            member.user
        ):
            continue
        valid.append(
            {
                "id": member.user.id,
                "name": member.user.full_name or candidate.get("name") or "Telegram user",
            }
        )
        if len(valid) == 2:
            return valid[0], valid[1]
    return None
