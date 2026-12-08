# ============================================================
#  🌸 Mikasa Bot — entry point
#
#  The features live in bot/mikasa_parts/, one module per area. Each module names what
#  it uses through the module that owns it (e.g. boot_config.dp, spaces_registry.bot_groups),
#  so there is no shared global namespace and no hidden dependency.
#  The standalone games and the /q feature live in bot/games/.
#
#  Modules are imported below in order. That order is the order handlers are registered,
#  so keep it. Add a feature: create a module in mikasa_parts/ and import it here, in order.
#
#  Run   : python -u -m bot.mikasa_bot   (from the repository root; Render's start command)
# ============================================================
import asyncio

# Feature modules below are imported for their side effect: importing them registers
# their handlers, so the imports look unused to linters but must stay.
# ruff: noqa: F401
from bot.mikasa_parts import (
    boot_config,
    premium_emoji,  # custom emoji on every outgoing message (middleware on the bot session)
    member_store,
    bits_storage,
    hack_game,  # before economy_chain_actions: /g and /end fall through to them when no Hack game is open
    members_settings_admin,
    keyboards_assets_start,
    callbacks_fun_meters,
    economy_chain_actions,
    couple_search_moderation,
    spaces_registry,
    panel_core,
    panel_groups,
    panel_commands,
    broadcast_massmod,
    mass_actions_members,
    scramble_wordseek,
    games_menu_hush,
    chat_party_games,
    bits_games_greetings_spam,
    stickers_join_inline,
    oops_errors,
    log_channel,  # /logtest and the log channel handler
    replies,
    style,
    main_database,
)

main = main_database.main


if __name__ == "__main__":
    asyncio.run(main())
