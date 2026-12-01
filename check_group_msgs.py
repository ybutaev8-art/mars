import asyncio
from telethon import TelegramClient

API_ID = 2040
API_HASH = "b18441a1ff607e10a989891a5462e627"

async def main():
    client = TelegramClient("data/test_runner_session", API_ID, API_HASH)
    await client.connect()
    group = await client.get_entity(-1004409414211)
    messages = await client.get_messages(group, limit=10)
    for m in reversed(messages):
        rep = f"reply_to={m.reply_to.reply_to_msg_id}" if m.reply_to else "no_reply"
        print(f"[{m.id}] {rep} sender={m.sender_id}: {m.text!r}")
    await client.disconnect()

if __name__ == "__main__":
    asyncio.run(main())
