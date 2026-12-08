"""Run this ONCE on your own computer to create MTPROTO_USER_SESSION for Render.

    pip install telethon
    python tools/make_session.py

It asks for your API ID, API hash and phone number, then prints a session string.
Put it in Render as the MTPROTO_USER_SESSION environment variable. Never share it:
it gives full access to your Telegram account.
"""

from telethon import TelegramClient
from telethon.sessions import StringSession

api_id = int(input("API ID: ").strip())
api_hash = input("API hash: ").strip()
with TelegramClient(StringSession(), api_id, api_hash) as client:
    print("\nMTPROTO_USER_SESSION=" + client.session.save())
