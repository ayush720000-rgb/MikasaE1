"""Mikasa's human replies for fallbacks, failures and command problems.

Rules for every line in this file:
  * never shows an error message, code, provider, key, quota or Telegram wording
  * one short line; the caller wraps it in a blockquote or note with small caps
  * several lines per kind; pick() never gives the same line twice in a row
The real error is logged by the caller. Users only ever see these lines.
"""

import random

POOLS: dict[str, tuple[str, ...]] = {
    # Anything unexpected on our side.
    "technical": (
        "Hmm, couldn't process that just now. Try again in a bit!",
        "Oops, something went wrong on my end. Give it another try!",
        "I'm having a little trouble right now. Try again shortly.",
        "That didn't go through on my side. Mind trying once more?",
        "My head's a bit fuzzy right now. Try again in a little while?",
        "I tripped over that one. Could you send it again in a moment?",
        "Something got stuck on my end. Give it another go soon!",
        "I couldn't finish that. Try again in a bit, I'll be right here.",
    ),
    # The AI side is busy or unavailable.
    "busy": (
        "I'm a little busy thinking right now. Ask me again in a bit?",
        "My thoughts are tangled at the moment. Try again shortly!",
        "Can't come up with a good answer just now. Ask again in a bit?",
        "I'm stuck on that one for the moment. Try again soon!",
        "Give me a little while and ask me again.",
        "Not quite ready to answer that. Try again in a bit?",
    ),
    # The connection dropped.
    "network": (
        "Lost my connection for a second. Try again in a moment?",
        "The line dropped on my side. Send it again shortly!",
        "I couldn't reach the group just now. One more try?",
        "Connection hiccup on my end. Give it another go in a bit.",
        "Signal's flaky right now. Try again in a moment.",
    ),
    # Too many requests at once.
    "retry": (
        "I'm getting a lot of requests right now. Try again in a few seconds.",
        "Slow down a little, I'm catching up. Try again in a bit.",
        "Too many things at once! Give me a few seconds and retry.",
        "I need a breather. Try again in a moment.",
        "Hold on a sec, I'm busy. Try again shortly.",
    ),
    # Action refused: a permission problem, never a "done" message.
    "forbidden": (
        "I can't do that here. Make sure I'm an admin with the rights it needs.",
        "That's outside what I'm allowed to do in this chat right now.",
        "I'm not able to act here. Check my admin permissions and try again.",
        "This chat isn't letting me do that. Make sure I have the right admin rights.",
    ),
    # Bot is missing a specific admin right.
    "no_rights": (
        "I'm missing an admin right this needs. Turn it on for me, then try again.",
        "I need a permission I don't have here. Grant it in the admin list and retry.",
        "Looks like I'm short one admin right for this. Add it and I'll give it a go.",
        "I can't do this without a permission I don't have yet. Add it, then try again.",
    ),
    # Target is an admin that only their promoter can demote.
    "admin_target": (
        "I can't act on that admin. Only the one who promoted them can remove their rights.",
        "That admin was promoted by someone else, so I can't remove them.",
        "I'm not able to touch that admin. Only their promoter can take their rights back.",
    ),
    # Target user is not in the group.
    "not_found": (
        "I can't find that person here. Reply to their message or send their @username.",
        "Who's that? I can't find them in this group. Try replying to them.",
        "I couldn't spot that user here. Send their @username or ID and I'll check.",
        "That person doesn't seem to be in this group.",
    ),
    # Input rejected (too long, broken formatting, wrong shape).
    "bad_input": (
        "That didn't look right. Try sending it again in a clearer format.",
        "Something about that input isn't working. Shorten it or simplify the formatting.",
        "I couldn't use that as sent. Check it and try again!",
    ),
    # Command needs a group admin.
    "not_admin": (
        "This one's for group admins only, sorry!",
        "Only admins can run this command here.",
        "You need to be an admin to use this.",
    ),
    # Command only works in groups.
    "groups_only": (
        "This command works in groups, not in private chats.",
        "Try this one in a group chat, it won't work here.",
    ),
    # Command needs a regular account, not a bot.
    "user_account_only": (
        "This needs to be sent from a regular account, not a bot.",
        "I can only run this from a personal account, sorry.",
    ),
    # Bot is not an admin here yet.
    "bot_not_admin": (
        "Please make me an admin first, so I can actually help.",
        "Add me as an admin here, then I can take care of that.",
        "I can't do much here until I'm an admin. Give me the rights first!",
    ),
    # A real, running mass action (state, not a permission).
    "mass_running": (
        "A mass action is already running here. Use /stop if you want to cancel it.",
        "Something is still running in this group. Wait for it or use /stop.",
    ),
    "voice_unavailable": (
        "I can't send voice messages right now. Try again later!",
        "My voice is taking a break at the moment. Check back soon?",
    ),
    "voice_failed": (
        "I couldn't make that voice message. Try again in a bit?",
        "The voice note didn't come out right. Give it another try shortly!",
    ),
    "spam_error": (
        "I had trouble with that spam run. Try again in a moment.",
        "That run hit a snag on my end. Give it another go shortly.",
    ),
}

# Moderation state lines: the command is redundant or blocked by the target's current state.
POOLS.update({
    "admin_mute": (
        "I can't mute an admin, so they keep their voice here.",
        "Admins can't be muted by me, sorry!",
    ),
    "admin_ban": (
        "I can't ban an admin. The group owner would need to step them down first.",
        "That's an admin, so I can't ban them from here.",
    ),
    "admin_kick": (
        "I can't kick an admin from here. Change their role first, then try again.",
        "That's an admin, so I can't remove them from the group.",
    ),
    "admin_protected": (
        "I can't take action on an admin here.",
        "Admins are off-limits for this one, sorry!",
    ),
    "already_muted": (
        "They're already muted, so there's nothing left to do.",
        "That user is already muted. Nothing to change!",
    ),
    "not_muted": (
        "They aren't muted, so there's nothing to undo.",
        "That user can already speak. Nothing to unmute!",
    ),
    "already_banned": (
        "They're already banned from this group.",
        "That user is already banned, so there's nothing to do here.",
    ),
    "banned_here": (
        "That user is banned here right now. Use /unban first if you want them back.",
        "They're banned from this group at the moment, so unban them first.",
    ),
    "not_banned": (
        "They aren't banned, so there's nothing to lift.",
        "That user isn't banned right now, so they're free to join.",
    ),
    "not_in_group": (
        "That user isn't in this group right now.",
        "I can't find that person in this group at the moment.",
    ),
    "already_owner": (
        "They already own this group.",
        "That person is the owner, so they're already at the top.",
    ),
    "already_admin": (
        "They're already an admin here.",
        "That person is already an admin, nothing to promote.",
    ),
    "owner_protected": (
        "I can't change the owner's rights. Only they can step down.",
        "The group owner can't be demoted by me.",
    ),
    "not_admin_target": (
        "They aren't an admin, so there's nothing to demote.",
        "That user isn't an admin right now.",
    ),
    "not_pinned": (
        "There's nothing pinned here right now.",
        "No pinned message to remove at the moment.",
    ),
    "pin_reply_needed": (
        "Reply to the message you want pinned, then send /pin.",
        "Reply to a message first, then use /pin to pin it.",
    ),
    "no_target": (
        "Reply to their message, or send their @username or user ID.",
        "Who should I act on? Reply to them or send their @username.",
    ),
})

# Admin and utility commands: /kickme, /spurge, /report.
POOLS.update({
    "admin_kickme": (
        "Admins can't use /kickme. Step down from admin first if you want to leave.",
        "/kickme is for regular members, sorry!",
    ),
    "spurge_reply_needed": (
        "Reply to the first message you want deleted, then use /spurge.",
        "Reply to the oldest message to clear from, then send /spurge.",
    ),
    "report_reply_needed": (
        "Reply to the message you want to report, then use /report.",
        "Reply to the message you're reporting, then send /report.",
    ),
})

POOLS.update({
    "broadcast_running": (
        "A broadcast is already going. Wait for it to finish first.",
        "Hold on, the last broadcast is still sending.",
    ),
})

# Permission, expiry, link, length and cooldown lines. Placeholders use {name} and are filled by pick_fmt().
POOLS.update({
    "creator_only": (
        "Only the group creator or the bot owner can use this.",
        "This one belongs to the group creator and the bot owner.",
    ),
    "owner_only": (
        "Only the bot owner can do this.",
        "That's for the bot owner only, sorry!",
    ),
    "perm_label": (
        "You don't have {label} access here. Ask the owner to turn it on.",
        "{label} isn't enabled for you. Ask the owner to add it.",
    ),
    "caller_right": (
        "You need the right to {right} to use this.",
        "This needs the {right} right, and you don't have it here.",
    ),
    "missing_right": (
        "I'm missing the {right} right for this. Turn it on for me, then try again.",
        "I need the {right} right to do that. Add it in the admin list first.",
    ),
    "need_add_admins": (
        "I need the Add New Admins right to promote anyone. Turn it on for me in the admin list.",
        "Promoting people needs Add New Admins. Switch it on for me, then try again.",
    ),
    "broadcast_perm": (
        "You don't have broadcast access here. Ask the owner to add it.",
        "Broadcasts are switched off for you. Ask the owner to enable them.",
    ),
    "too_long": (
        "That's too long for one message. Keep it under 4,096 characters.",
        "That message is too long to send. Shorten it a little and try again.",
    ),
    "bad_link": (
        "That doesn't look like a valid message link.",
        "I couldn't read that link. Copy the message link again and send it.",
    ),
    "link_unreachable": (
        "I can't open that link. Make sure it's from a public group I'm in.",
        "I can't reach that message. Check the link and that I'm in its group.",
    ),
    "link_other_group": (
        "That link is from a different group than the one you picked. Change the group or end the session first.",
        "That message belongs to another group. Switch groups or end this session first.",
    ),
    "bad_emoji": (
        "That doesn't look like an emoji. Try something like 👍 before the link.",
        "I need a single emoji before the link, like 👍.",
    ),
    "delete_failed": (
        "I couldn't delete that message. Check the ID and that I can delete messages here.",
        "That message didn't go. Double-check the ID and my delete rights.",
    ),
    "anon_admin": (
        "Turn off anonymous admin mode, then try again.",
        "Anonymous admin mode is on. Switch it off, then send that again.",
    ),
    "self_action": (
        "I can't take action on myself.",
        "Nice try, but I won't act on myself.",
    ),
    "self_target": (
        "You can't use this command on yourself.",
        "That one needs someone other than you as the target.",
    ),
    "anon_target": (
        "I can't take action on anonymous admins.",
        "That message is from an anonymous admin, so I can't act on them.",
    ),
    "expired": (
        "This one has expired. Run the command again to get a fresh one.",
        "That's out of date now. Send the command again.",
    ),
    "cooldown": (
        "Easy there! Give it a little while before running that again.",
        "That's on cooldown. Try again in a moment.",
    ),
    "timed_out": (
        "That took too long, so I stopped where I was.",
        "I ran out of time and stopped at the last point I reached.",
    ),
    "not_in_list": (
        "That one isn't on the list.",
        "I can't find that entry in the list.",
    ),
    "check_failed": (
        "I couldn't check that user's admin status. Try again in a moment.",
        "I can't confirm that user's status right now. Try again shortly.",
    ),
    "no_result": (
        "I couldn't find a readable answer for that. Try asking in a different way?",
        "Nothing useful came back for that one. Try rephrasing it?",
    ),
    "bad_text": (
        "Please send a word or short phrase, up to 60 characters.",
        "That needs a short word or phrase, up to 60 characters.",
    ),
    "speak_text": (
        "Add the text you want me to say after the command.",
        "Send the words you want me to speak, right after the command.",
    ),
    "muted_here": (
        "I'm muted in that group, so I can't send messages there.",
        "I can't talk in that group right now, since I've been muted.",
    ),
    "need_admin_there": (
        "I need admin rights in that group first.",
        "Make me an admin in that group, then try again.",
    ),
    "group_older": (
        "Older groups I never saw can't be found yet.",
        "I can't list groups I haven't seen yet.",
    ),
})


def pick_fmt(kind: str, **values) -> str:
    """pick(kind) with {placeholders} filled in."""
    return pick(kind).format(**values)

POOLS.update({
    "cast_not_found": (
        "I couldn't find that user. Send their numeric ID, or a group's full ID starting with -100.",
        "I don't know that user yet. Use their numeric ID, or -100 followed by the group's ID.",
    ),
})

_last: dict[str, str] = {}


def pick(kind: str) -> str:
    """A line for this kind, never the same line twice in a row."""
    pool = POOLS[kind]
    last = _last.get(kind)
    choices = [line for line in pool if line != last] or list(pool)
    line = random.choice(choices)
    _last[kind] = line
    return line
