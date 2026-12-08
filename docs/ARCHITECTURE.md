# How this codebase works

Read this before changing code, especially if an AI is making the change.

## Where things live

- `bot/mikasa_bot.py` is the entry point. It imports the feature modules in a fixed order. That order is the order Telegram handlers are registered in, so do not reorder the list.
- `bot/mikasa_parts/` holds the bot's features, one area per module or package.
- `bot/games/` holds the standalone games and the /q feature.
- `bot/mikasa_parts/store.py` is the one place JSON data sets are read and written. See `docs/PERSISTENCE.md`.

Run it from the repository root: `python -u -m bot.mikasa_bot`.

## Split features are packages

A large feature is a package, for example `bot/mikasa_parts/bits_storage/`. Its `__init__.py` imports the parts in order:

    from . import bits_config, bits_io, chain_state, ...   # order matters

Each part is a plain module that holds one slice of the feature. Other code refers to a part by name, never to the package:

    bits_storage.bits_io._load_bits()        # good: names the owning part
    bits_storage._load_bits()                # wrong: the package does not export it

To add a feature, create a module in `mikasa_parts/` and add its import to `mikasa_bot.py` in the right place. To add a part to a split feature, add its file and its name to the package `__init__.py` in the right place.

## The shared-state rule

A module-level variable that a function changes with `global` must live in the same part as that function. Otherwise the change happens in one part's copy and the other part never sees it.

Other parts read that variable through its owning part, so they always see the current value:

    # in bits_io.py
    _BITS_DB = False
    def _save_bits(): global _BITS_VERSION; _BITS_VERSION += 1

    # in another part
    if bits_storage.bits_io._BITS_DB: ...

`tests/test_structure.py` checks the references. The part that rebinds a global must own it. The splitting tools kept these rules; when you add code by hand, follow them.

## Import order rule

A part may import only parts that come before it in its package's `__init__.py`. An import of a later part would register that part's handlers earlier than intended and could change which handler wins when two could match. `tests/test_structure.py` enforces this.

Handlers are registered with decorators such as `@boot_config.dp.message(...)`. Their order is recorded in `tests/handler_order.json`. `tests/test_import_smoke.py` fails if the order changes. If you change order on purpose, regenerate the snapshot:

    python tests/handler_order.py . | tail -1 > tests/handler_order.json

## Making a change

1. Find the part that owns the behaviour. The package `__init__.py` lists them, and each part starts with a docstring that says what it does.
2. Keep the change inside that part where you can. Use the owner-qualified form for anything from another part.
3. Run the tests (below). Read any failure before changing a test.
4. If you add a setting, add it to `.env.example` and read it with `os.getenv` in `boot_config.py` or the feature's part.
5. If you add a data set, add it to `store.NAMESPACES`. Unknown names raise `KeyError` on purpose.

## Tests

    python -m unittest discover -t . -s tests -v

- `tests/test_bits_logic.py`: Bits levels, points, the leaderboard, text styling, and WordChain turn timing.
- `tests/test_economy_logic.py`: amount parsing, cooldown text, and Telegram's UTF-16 entity offsets.
- `tests/test_game_logic.py`: Emoji Guess, Word Scramble, Hush, WordSeek, and Rapid Typing rules, plus checks on the game content.
- `tests/test_structure.py`: the split-package rules above.
- `tests/test_import_smoke.py`: loads every module, and checks handler order against the snapshot.
- `tests/test_store.py`: the JSON data layer.
- `tests/test_premium_emoji.py`: premium (custom) emoji on outgoing messages, checked against the real aiogram (entity offsets, HTML tags, the Emoji Guess exclusion, the retry on rejection).
- `tests/test_project.py`: compile check, requirements, deploy config, and that no secrets are in the code.

What the tests cannot check: real Telegram behaviour, the Groq and Gemini responses, the database, and the timing of live games. After a change that touches those, run the bot once locally with a test group and try the command.

## Common mistakes

- Writing `global x` in one part and reading `x` from another. Read it through its owner instead.
- Adding a bare `import something` for a bot module. Use the package form, for example `from bot.games import emojiguess`.
- Reordering the imports in `mikasa_bot.py` or a package `__init__.py`.
- Starting a file with a script path or `sys.path` change. The bot runs as a package; use package imports.
- Putting a token, key or session string in code. Use `.env`.
