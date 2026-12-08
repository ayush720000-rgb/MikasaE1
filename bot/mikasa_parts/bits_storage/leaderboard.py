"""Shop text and leaderboard.

Part of bot/mikasa_parts/bits_storage/ (one of several parts)."""

import re

from .. import boot_config
from ..lazy import LazyModule
from . import bits_config
from . import bits_io

members_settings_admin = LazyModule("bot.mikasa_parts", "members_settings_admin")


def _shop_text() -> str:
    lines = ["<b>🛍 $BITS SHOP</b>", "<blockquote>"]
    for key, item in bits_config.SHOP_ITEMS.items():
        lines.append(
            f"{item['emoji']} <b>{key.capitalize()}</b> — <code>{item['price']} $Bits</code>\n<i>{item['desc']}</i>"
        )
    lines.extend(["</blockquote>", "Buy with: <code>/buy teddy</code>"])
    return "\n".join(lines)


def _leaderboard_medal(rank: int) -> str:
    if rank <= 3:
        return ("🥇", "🥈", "🥉")[rank - 1]
    return {
        4: "4️⃣",
        5: "5️⃣",
        6: "6️⃣",
        7: "7️⃣",
        8: "8️⃣",
        9: "9️⃣",
        10: "🔟",
    }.get(rank, f"#{rank}")


def _lb_mention_text(user_id: int, profile: dict) -> str:
    """Prefer a player's Telegram display name; the rendered name is clickable."""
    name = str(profile.get("name") or "").strip()
    if not name:
        for members in reversed(tuple(boot_config.seen_members.values())):
            if not isinstance(members, dict):
                continue
            member = members.get(user_id, members.get(str(user_id)))
            if isinstance(member, dict):
                name = str(member.get("name") or "").strip()
                if name:
                    break
    return " ".join(name.split())[:48] or "User"


def _leaderboard_player_line(
    user_id: int,
    profile: dict,
    rank: int,
    details: str,
    viewer_id: int | None,
) -> str:
    mention = members_settings_admin.mentions_members.make_mention(user_id, _lb_mention_text(user_id, profile))
    return f"{_leaderboard_medal(rank)} {mention} • {details}"


LB_METRICS = ("money", "kills", "xp", "points")

# metric -> (score field, tie-break field, icon, small-caps title, table column)
LB_META = {
    "money": ("balance", "kills", "💰", "ᴍᴏɴᴇʏ", "ʙɪᴛꜱ"),
    "kills": ("kills", "balance", "🔫", "ᴋɪʟʟꜱ", "ᴋɪʟʟꜱ"),
    "xp": ("xp", "balance", "⭐", "ʟᴇᴠᴇʟ", "ʟᴇᴠᴇʟ"),
    "points": ("points", "xp", "✴️", "ᴘᴏɪɴᴛꜱ", "ᴘᴏɪɴᴛꜱ"),
}


def _lb_value(profile: dict, metric: str) -> str:
    """Plain score text for a leaderboard row (level boards show Lv + XP)."""
    field = LB_META[metric][0]
    value = bits_config._safe_int(profile.get(field, 0))
    if metric == "xp":
        return f"ʟᴠ {value // 100} · {value:,} xᴘ"
    return f"{value:,}"


def _lb_rank(data, chat_id, viewer_id, scope, metric):
    """Shared ranking for the Money / Kills / XP / Points leaderboards.

    The ranked list is cached until the stored Bits change, so repeated views and
    category switches don't re-read every profile. Viewer rank is always computed fresh.
    """
    metric = metric if metric in LB_METRICS else "money"
    scope = scope if scope in {"global", "group"} else "global"
    field, tie = LB_META[metric][0], LB_META[metric][1]
    group_ids = None
    if scope == "group":
        # Only people actually recorded in this group (their messages, joins and button taps).
        # The viewer is not added: someone who never took part in this group doesn't appear on its board.
        members = {int(uid) for uid in boot_config.seen_members.get(chat_id, {})} if chat_id is not None else set()
        group_ids = frozenset(members)
    key = (bits_io._BITS_VERSION, metric, scope, group_ids)
    # _BITS_VERSION only describes the live Bits store. A caller-supplied dict with the same
    # version must never reuse another ranking, so only real store snapshots are cached.
    cacheable = isinstance(data, (bits_io._BitsView, bits_io._BitsFileSnapshot))
    base = bits_io._LB_CACHE.get(key) if cacheable else None
    if base is None:
        profiles: dict[int, dict] = {}
        for raw_id, profile in data.items():
            if not isinstance(profile, dict):
                continue
            try:
                user_id = int(raw_id)
            except (TypeError, ValueError):
                continue
            if profile.get("is_bot") or profile.get("is_deleted"):
                continue
            profiles[user_id] = profile
        players = list(profiles.items())
        if group_ids is not None:
            players = [(uid, p) for uid, p in players if uid in group_ids]
        ranked_all = sorted(
            players,
            key=lambda pair: (
                -bits_config._safe_int(pair[1].get(field, 0)),
                -bits_config._safe_int(pair[1].get(tie, 0)),
                pair[0],
            ),
        )
        base = {
            "profiles": profiles,
            "ranked": ranked_all,
            "has_scores": any(bits_config._safe_int(p.get(field, 0)) for _, p in ranked_all),
        }
        if cacheable:
            # Old-version rankings can never be hit again; keep the cache small so each
            # parsed copy of every profile is released quickly.
            if len(bits_io._LB_CACHE) >= 4 or any(k[0] != bits_io._BITS_VERSION for k in bits_io._LB_CACHE):
                bits_io._LB_CACHE.clear()
            bits_io._LB_CACHE[key] = base
    ranked_all = base["ranked"]
    viewer_rank = None
    if viewer_id is not None:
        viewer_rank = next((i for i, (uid, _) in enumerate(ranked_all, 1) if uid == viewer_id), None)
    return {
        "metric": metric,
        "scope": scope,
        "field": field,
        "profiles": base["profiles"],
        "ranked": ranked_all,
        "viewer_rank": viewer_rank,
        "has_scores": base["has_scores"],
    }


def _leaderboard_text(
    data: dict[str, dict],
    chat_id: int | None = None,
    viewer_id: int | None = None,
    scope: str = "global",
    metric: str = "money",
) -> str:
    """HTML caption fallback (used if the Rich Message API is unavailable)."""
    r = _lb_rank(data, chat_id, viewer_id, scope, metric)
    metric, scope, ranked_all = r["metric"], r["scope"], r["ranked"]
    _field, _tie, icon, title, _column = LB_META[metric]
    scope_icon = "🌍" if scope == "global" else "👥"
    head = (
        f"<blockquote>👑 <b>{bits_config._bold_serif('MIKASA LEADERBOARD')}</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"• {icon} <b>{bits_config._bold_sans(title + ' Ranking')}</b>\n"
        f"• {scope_icon} <b>{bits_config._bold_sans(scope.title())}</b> · {bits_config._bold_sans('Players')} : <b>{len(ranked_all)}</b></blockquote>"
    )
    footer = ""
    if viewer_id is not None:
        mine = r["profiles"].get(viewer_id, {})
        rank = r["viewer_rank"]
        footer = (
            f"<blockquote>• 👤 <b>{bits_config._bold_sans('Your Rank')}</b> : <b>{'#' + str(rank) if rank else '—'}</b>\n"
            f"• {icon} <b>{bits_config._bold_sans('Your ' + title)}</b> : <b>{_lb_value(mine, metric)}</b></blockquote>"
        )

    def build(limit: int) -> str:
        if not ranked_all or (metric != "money" and not r["has_scores"]):
            msg = f"no {metric} recorded yet" if ranked_all else "no players yet"
            body = f"<blockquote><i>{bits_config._small_caps(msg)}</i></blockquote>"
        else:
            rows = [
                "• " + _leaderboard_player_line(uid, p, rank, f"<b>{_lb_value(p, metric)}</b>", viewer_id)
                for rank, (uid, p) in enumerate(ranked_all[:limit], 1)
            ]
            body = "<blockquote>" + "\n".join(rows) + "</blockquote>"
        return "\n".join(part for part in (head, body, footer) if part)

    limit = 10
    text = build(limit)
    while limit > 3 and len(re.sub(r"<[^>]+>", "", text)) > 980:  # Telegram caption limit is 1024
        limit -= 1
        text = build(limit)
    return text
