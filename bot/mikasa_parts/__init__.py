"""Mikasa's features, one module per area. Each module names what it uses through its owning
module (e.g. boot_config.dp, spaces_registry.bot_groups) instead of a shared global namespace.
bot/mikasa_bot.py imports them in order; that order is the order handlers are registered."""
