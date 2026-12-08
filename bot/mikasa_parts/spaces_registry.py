import asyncio
import html
import logging

from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError

from . import boot_config
from . import store
from . import member_store
from . import bits_storage
from . import members_settings_admin
from . import keyboards_assets_start
from . import economy_chain_actions
from .lazy import LazyModule

broadcast_massmod = LazyModule(__package__, "broadcast_massmod")
mass_actions_members = LazyModule(__package__, "mass_actions_members")
chat_party_games = LazyModule(__package__, "chat_party_games")


# ── Groups registry: every group Mikasa is in, kept across restarts ──
# Used by /panel (Spaces → Groups), /gcast and the owner-session backfill.


class _Registry(dict):
    """chat_id -> title, kept in memory and saved through the store so it survives restarts."""

    def __init__(self, namespace: str):
        super().__init__()
        self.namespace = namespace

    def load(self) -> None:
        try:
            raw = store.get(self.namespace)
            if raw is None:
                return
            if not isinstance(raw, dict):
                raise ValueError("group registry must be a JSON object")
            self.update({int(k): str(v) for k, v in raw.items()})
        except Exception as exc:
            logging.warning("Could not load group registry %s: %s", self.namespace, exc)

    def save(self) -> None:
        try:
            store.set(self.namespace, {str(k): v for k, v in self.items()})
        except Exception:
            logging.warning("Could not save group registry %s", self.namespace, exc_info=True)


bot_groups = _Registry("bot_groups")  # every group Mikasa has seen
panel_sessions: dict[int, dict] = {}  # user_id -> {"chat_id", "title", "at"}
PANEL_SESSION_TTL = 1800
PANEL_PAGE_SIZE = 6


def _load_bot_groups() -> None:
    bot_groups.load()


def _note_group(chat) -> None:
    """Remember a group or supergroup Mikasa is in."""
    chat_type = getattr(chat, "type", None)
    if chat_type not in ("group", "supergroup"):
        return
    title = (getattr(chat, "title", None) or str(chat.id))[:64]
    if bot_groups.get(chat.id) != title:
        bot_groups[chat.id] = title
        bot_groups.save()


async def _preview_messages(chat_id: int, ids: list[int], limit: int = 12) -> list[str] | None:
    """Who wrote what in these messages, read with the owner session. None if the session isn't set."""
    if (
        not mass_actions_members.zombies_members.MTPROTO_USER_SESSION
        or not boot_config.API_ID
        or not boot_config.API_HASH
        or not ids
    ):
        return None
    try:
        from telethon import TelegramClient as _UserClient
        from telethon.sessions import StringSession
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return None
    client = _UserClient(
        StringSession(mass_actions_members.zombies_members.MTPROTO_USER_SESSION),
        int(boot_config.API_ID),
        boot_config.API_HASH,
    )
    try:
        await client.connect()
        if not await client.is_user_authorized():
            return None
        entity = await client.get_entity(chat_id)
        found = await client.get_messages(entity, ids=ids[-limit:])
        lines = []
        for msg in reversed([m for m in found if m is not None]):
            who = getattr(msg.sender, "first_name", None) or "someone"
            body = (msg.message or "").replace("\n", " ").strip()
            body = body[:60] + ("…" if len(body) > 60 else "") if body else f"[{'media' if msg.media else 'service'}]"
            lines.append(f"• <b>{html.escape(who)}</b>: {html.escape(body)}")
        return lines
    except Exception:
        logging.warning("Could not preview messages in %s", chat_id, exc_info=True)
        return None
    finally:
        try:
            await client.disconnect()
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)


async def _user_kicked_ids(chat_id: int) -> set[int]:
    """Ids of everyone banned in this group (bots can't list bans through the Bot API)."""
    # First choice: the bot's own MTProto client (API_ID/API_HASH), no extra account needed.
    if await mass_actions_members.zombies_members._mtproto_start():
        try:
            from telethon.tl.types import ChannelParticipantsKicked

            async def _bans():
                return {
                    int(u.id)
                    async for u in mass_actions_members.zombies_members._mt_client.iter_participants(
                        chat_id, filter=ChannelParticipantsKicked
                    )
                }

            return await asyncio.wait_for(_bans(), timeout=120)  # a stalled Telegram call must not freeze /unbanall
        except Exception:
            logging.warning("Bot-token ban list failed for %s, trying the owner session", chat_id, exc_info=True)
    if (
        not mass_actions_members.zombies_members.MTPROTO_USER_SESSION
        or not boot_config.API_ID
        or not boot_config.API_HASH
    ):
        return set()
    try:
        from telethon import TelegramClient as _UserClient
        from telethon.sessions import StringSession
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return set()
    client = _UserClient(
        StringSession(mass_actions_members.zombies_members.MTPROTO_USER_SESSION),
        int(boot_config.API_ID),
        boot_config.API_HASH,
    )
    try:
        await client.connect()
        if not await client.is_user_authorized():
            logging.warning("Ban list skipped: MTPROTO_USER_SESSION is not logged in")
            return set()
        entity = await client.get_entity(chat_id)
        return {int(user.id) async for user in client.iter_participants(entity, filter=ChannelParticipantsKicked)}
    except Exception:
        logging.warning("Could not read the ban list for %s", chat_id, exc_info=True)
        return set()
    finally:
        try:
            await client.disconnect()
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)


_MTPROTO_VAR_HELP = {
    "MTPROTO_USER_SESSION": "your account's Telethon string session (needed to scan your groups)",
    "API_ID": "the number from my.telegram.org",
    "API_HASH": "the hash from my.telegram.org",
}


def _mtproto_missing() -> list[str]:
    """Names of the MTProto settings that are empty in this process (empty list = configured)."""
    checks = (
        ("MTPROTO_USER_SESSION", mass_actions_members.zombies_members.MTPROTO_USER_SESSION),
        ("API_ID", boot_config.API_ID),
        ("API_HASH", boot_config.API_HASH),
    )
    return [name for name, value in checks if not value]


async def _refresh_known_groups() -> tuple[int, int, int]:
    """
    Check every group Mikasa knows, using only the bot token: refresh names, and drop groups
    she has left or was removed from. Groups that fail for a temporary reason are kept.
    """
    checked = renamed = removed = 0
    me = await boot_config._bot_me()
    for cid, title in list(bot_groups.items()):
        checked += 1
        try:
            member = await boot_config.bot.get_chat_member(cid, me.id)
            if member.status in {"left", "kicked"}:
                _forget_group(cid)
                removed += 1
                continue
            chat = await boot_config.bot.get_chat(cid)
            new_title = (getattr(chat, "title", None) or title)[:64]
            if new_title != title:
                bot_groups[cid] = new_title
                renamed += 1
        except (TelegramForbiddenError, TelegramBadRequest):
            _forget_group(cid)  # kicked, or the chat no longer exists
            removed += 1
        except Exception:
            logging.warning("Group refresh skipped for %s (will retry later)", cid, exc_info=True)
        await asyncio.sleep(0.05)
    bot_groups.save()
    return checked, renamed, removed


async def _seed_groups_from_user_session() -> tuple[int | None, str]:
    """
    Find every group where Mikasa is a member, using the owner's user account.
    Returns (groups_found, "") on success, or (None, reason) when the scan could not run.
    """
    missing = _mtproto_missing()
    if missing:
        return None, "I can't list older groups right now"
    try:
        from telethon import TelegramClient as _UserClient
        from telethon.sessions import StringSession
        from telethon.errors import UserNotParticipantError
    except Exception:
        logging.warning("Group backfill skipped: telethon not available")
        return None, "telethon is not installed on the server"
    client = _UserClient(
        StringSession(mass_actions_members.zombies_members.MTPROTO_USER_SESSION),
        int(boot_config.API_ID),
        boot_config.API_HASH,
    )
    found = 0
    try:
        await client.connect()
        if not await client.is_user_authorized():
            logging.warning("Group backfill skipped: MTPROTO_USER_SESSION is not logged in")
            return None, "MTPROTO_USER_SESSION is not logged in (create a new string session)"
        me = await boot_config._bot_me()
        async for dialog in client.iter_dialogs():
            entity = dialog.entity
            if not dialog.is_group:
                continue
            try:
                await client.get_permissions(entity, me.username)  # raises if Mikasa isn't in it
            except UserNotParticipantError:
                continue
            except Exception:
                logging.warning("Unexpected error in %s", __name__, exc_info=True)
                continue
            bot_groups[dialog.id] = (dialog.name or str(dialog.id))[:64]
            found += 1
            await asyncio.sleep(0.4)
        bot_groups.save()
        logging.info("Group backfill finished: %d group(s) with Mikasa", found)
        return found, ""
    except Exception as exc:
        logging.warning("Group backfill failed", exc_info=True)
        if found:
            bot_groups.save()
        return (found or None), f"scan stopped early ({type(exc).__name__})"
    finally:
        try:
            await client.disconnect()
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)


def _forget_all_ram() -> None:
    """Clear everything Mikasa keeps in Render's RAM. MongoDB and the local files are not touched."""
    member_store.forget_ram()
    for container in (
        boot_config.chat_history,
        boot_config.seen_members,
        members_settings_admin.mod_target.seen_bots,
        broadcast_massmod.shared_state.dm_users,
        bot_groups,
        chat_party_games.conversation_replies._conversation_reply_ids,
        bits_storage.bits_io._LB_CACHE,
        members_settings_admin.member_sync._mt_sync_at,
        members_settings_admin.member_sync._mt_fail_at,
        members_settings_admin.member_sync._mt_deleted_ids,
        members_settings_admin.mentions_members._welcome_settings,
        keyboards_assets_start.assets_welcome._last_welcome,
        keyboards_assets_start.assets_welcome._last_couple,
        keyboards_assets_start.assets_welcome._last_start_card,
        economy_chain_actions.econ_core.pending_cleardb,
        broadcast_massmod.shared_state.pending_broadcasts,
        broadcast_massmod.shared_state.capture_sessions,
    ):
        container.clear()
    boot_config._release_memory()


def _forget_group(chat_id: int) -> None:
    if bot_groups.pop(chat_id, None) is not None:
        bot_groups.save()
