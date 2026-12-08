<div align="center">

![Mikasa Bot](https://capsule-render.vercel.app/api?type=waving&color=gradient&customColorList=17,19,30&height=220&section=header&text=Mikasa%20Bot&fontSize=68&fontColor=ffffff&animation=fadeIn&fontAlignY=38&desc=games%20%C2%B7%20economy%20%C2%B7%20moderation&descAlignY=58&descSize=20)

![Typing SVG](https://readme-typing-svg.demolab.com?font=Dancing+Script&size=28&duration=3000&pause=1000&color=FF8FC7&center=true&vCenter=true&width=640&lines=Games%2C+economy+and+moderation+in+one+bot;Chat+with+her+in+any+group;Built+for+Telegram+groups)

[![Telegram](https://img.shields.io/badge/Telegram-Chat%20with%20Mikasa-2CA5E0?style=for-the-badge&logo=telegram&logoColor=white)](https://t.me/Ig_MikasaBot)
[![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=for-the-badge&logo=python&logoColor=white)](.python-version)
[![aiogram](https://img.shields.io/badge/aiogram-3.31-2CA5E0?style=for-the-badge)](requirements.txt)
[![Render](https://img.shields.io/badge/Deploy-Render-46E3B7?style=for-the-badge&logo=render&logoColor=black)](render.yaml)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED?style=for-the-badge&logo=docker&logoColor=white)](docker-compose.yml)

<br>

<a href="bot/assets/welcome/welcome.mp4">
  <img src="docs/welcome-poster.jpg" width="560" alt="Welcome video: Welcome to Mikasa Bot" />
</a>

<sub>▶ Click the picture to watch the welcome video</sub>

<br><br>

[**About**](#about) · [**Features**](#features) · [**Architecture**](#architecture) · [**Quick start**](#quick-start) · [**Configuration**](#configuration) · [**Deploy**](#deploy) · [**Tests**](#tests)

</div>

---

<a id="about"></a>

## 💖 About

Mikasa is a group-chat Telegram bot. She replies to people in chat, runs games right in the group, keeps a **Bits** economy going, and gives admins the tools to keep things tidy.

<br>

<a id="features"></a>

## ✨ Features

<table>
<tr>
<td width="50%" valign="top">

### 💬 Chat
Mention her by **@username** or her name and she answers, with optional text-to-speech voice notes.

### 🎮 Party games
Tic-tac-toe, Four Dots, Rapid Typing, Hush and a bomb game, plus a chess launch card and links to the Ludo Mini App and the UNO bot.

### 🔤 Word games
**Word Scramble**, **WordSeek**, **Emoji Guess** and **WordChain**, drawn from a list of about **5,650 everyday English words**.

</td>
<td width="50%" valign="top">

### 🪙 Bits economy
Earn, spend and gamble Bits. Includes a shop, a leaderboard, levels and a daily puzzle.

### 🛡️ Moderation
Mass kick, ban, promote, demote and lock mentions. Find zombie accounts and clean them up.

### 📣 Broadcasts
`/allcast` · `/dmcast` · `/gcast` · `/cast`. Reply to a message to send it exactly, or pick anonymous or visible sending with `/sendmode`.

### 🧰 Admin panel
Settings, groups and bot rights, all from one menu.

</td>
</tr>
</table>

<details>
<summary><b>🌟 Premium emoji</b></summary>

<br>

Every emoji Mikasa sends is shown as a premium (animated) emoji to people with Telegram Premium. Everyone else still sees the normal emoji. The emoji and their ids are listed in [`bot/data/premium_emoji_ids.csv`](bot/data/premium_emoji_ids.csv). The code is in [`bot/mikasa_parts/premium_emoji.py`](bot/mikasa_parts/premium_emoji.py).

Rich messages (the leaderboard, font and game cards) get premium emoji too, including labels inside rich buttons. An inline button can't hold a custom emoji in its text, so the first premium emoji of its label becomes the button icon. Reply keyboard buttons are left alone, because pressing one sends its text back to the bot.

Emoji inside links, code and blocks stay normal, and Emoji Guess keeps its own emoji on purpose.

Broadcasts can also place a premium emoji with its id in brackets right after a normal emoji:

```text
🔥 [5278702045883292456]
```

It works in messages, captions and button labels. In a button, the id becomes the button icon:

```text
[Shop [5278702045883292456]](buttonurl:example.com)
```

</details>

<details>
<summary><b>🎲 The word games in short</b></summary>

<br>

| Game | How it plays |
| --- | --- |
| 🔤 **Word Scramble** | Unscramble the letters before the timer runs out. |
| 🧩 **WordSeek** | Guess the hidden word. Each guess gets letter-by-letter feedback. |
| 🎭 **Emoji Guess** | Work out the brand, movie or everyday item from a row of emoji. |
| ⛓️ **WordChain** | Each word must start with the last letter of the word before it, against the clock. |
| 🤫 **Hush** | Guess the word from masked letters, using paid hints if you need them. |

</details>

<br>

<a id="architecture"></a>

## 🏗️ Architecture

```mermaid
flowchart LR
    Telegram([Telegram]) --> Entry["bot/mikasa_bot.py<br/>entry point"]
    Entry --> Parts["bot/mikasa_parts/<br/>features, one area per module"]
    Entry --> Games["bot/games/<br/>standalone games and /q"]
    Parts --> Store[(store<br/>JSON or MongoDB)]
    Games --> Store
    Parts --> AI{{"Groq · Gemini"}}
    Games --> AI
    Parts --> MTProto{{"Telethon<br/>member lists"}}
    classDef accent fill:#FF8FC7,stroke:#c2185b,color:#111;
    class Entry accent;
```

Handler order is part of the design. `bot/mikasa_bot.py` imports the feature modules in a fixed order, and that order decides which handler wins when two could match. [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) explains the rules, and [`docs/PERSISTENCE.md`](docs/PERSISTENCE.md) explains how data is stored.

<br>

## 🧱 Tech stack

| Layer | Technology |
| --- | --- |
| 🤖 Bot framework | ![aiogram](https://img.shields.io/badge/aiogram%203-2CA5E0?style=flat-square) |
| 👤 User account | Telethon (MTProto, for member lists and `/q`) |
| 🧠 AI | Groq (chat and riddles) · Gemini (text-to-speech and search) |
| 💾 Storage | JSON files, or MongoDB through `MONGODB_URI` |
| ☁️ Hosting | Render (Python web service with `/health`), or Docker |

<br>

## 🗂️ Project layout

```text
bot/
├── mikasa_bot.py        entry point; feature modules load in order
├── mikasa_parts/        bot features, one area per module or package
├── games/               standalone games and the /q quote feature
├── assets/              images, welcome video and section artwork
└── data/                emoji puzzle bank and the common-word list
docs/                    ARCHITECTURE.md · PERSISTENCE.md · poster image
tests/                   unit, structure and import tests
tools/                   word-list builder and session maker
render.yaml              Render deployment
docker-compose.yml       Docker deployment
requirements.txt         Python packages
```

<br>

<a id="quick-start"></a>

## 🚀 Quick start

<details open>
<summary><b>💻 Run locally</b></summary>

<br>

```bash
pip install -r requirements.txt
cp .env.example .env          # then fill in your values; never commit .env
python -u -m bot.mikasa_bot   # run from the repository root
```

</details>

<details>
<summary><b>🐳 Run with Docker</b></summary>

<br>

```bash
cp .env.example .env          # fill in your values
docker compose up -d --build  # build and start in one step
```

| Task | Command |
| --- | --- |
| Logs | `docker compose logs -f mikasa` |
| Stop | `docker compose down` |
| Update after a code change | `docker compose up -d --build` |

Data is kept in the `./data` folder on your machine.

</details>

<br>

<a id="configuration"></a>

## ⚙️ Configuration

Every setting is an environment variable. The full list, with comments, is in [`.env.example`](.env.example).

| Variable | Needed? | What it does |
| --- | --- | --- |
| `BOT_TOKEN` | **Required** | Your Telegram bot token. |
| `MONGODB_URI` | Optional | Store data in MongoDB. Leave it empty to use JSON files. |
| `MONGODB_DB` | Optional | Database name, default `mikasa`. |
| `DATA_DIR` | Optional | Folder for JSON data. Defaults to `bot/`. |
| `API_ID` · `API_HASH` | Optional | Turn on the MTProto login for member lists, `/q` and @username lookups. |
| `MTPROTO_USER_SESSION` | Optional | User session from `tools/make_session.py`, for full member lists. |
| `GROQ_API_KEY` (+ `_2` to `_4`) | Optional | Chat and riddles. Extra keys spread the load. |
| `GEMINI_TTS_API_KEY` · `GEMINI_SEARCH_API_KEY` (+ numbered keys) | Optional | Text-to-speech and search. |

<br>

<a id="deploy"></a>

## ☁️ Deploy

<details>
<summary><b>🟢 Render</b></summary>

<br>

1. Push this folder to a GitHub repository.
2. In Render, choose **New → Blueprint** and select the repository. Render reads [`render.yaml`](render.yaml).
3. Fill in the secret variables in the Render dashboard. Never commit them.
4. Deploy. The health check is `/health`.

For data that survives redeploys, set `MONGODB_URI`, or point `DATA_DIR` at a persistent disk such as `/data`.

</details>

<br>

<a id="tests"></a>

## 🧪 Tests

```bash
python -m unittest discover -t . -s tests -v
```

Run them from the repository root. They run offline and cannot send messages.

| Area | What it checks |
| --- | --- |
| 🎮 Game and economy logic | Bits, economy, game rules and game content |
| 🧱 Structure and imports | Split features resolve, and handlers register in the recorded order |
| 💾 Data layer | Round-trips, restarts, atomic writes, corrupt-file handling and `/cleardb` |
| 🔎 Static checks | Files compile, imports resolve, and no tokens are written into the code |

<br>

## 📚 Word lists

`bot/data/common_words.txt` holds about 5,650 everyday English words (3 to 10 letters). To rebuild it:

```bash
pip install wordfreq faker cmudict
python tools/build_common_words.py
```

<br>

## 🧹 Caches, data and security

- `bot/emoji/` holds emoji images that `/q` downloads once. It is safe to delete at any time.
- In-memory caches are cleared on restart.
- Live player balances and game history are never part of the repository. The bot starts empty if the JSON files are missing.
- Never commit `.env`, bot tokens, API keys or the MTProto session string. The session is stored as a data set (`mtproto_session`), not as a file in the repo.

<br>

---

<div align="center">

![Footer](https://capsule-render.vercel.app/api?type=waving&color=gradient&customColorList=17,19,30&height=110&section=footer)

<sub>*Say hi to Mikasa* 💕</sub>

</div>
