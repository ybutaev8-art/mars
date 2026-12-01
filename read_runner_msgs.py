import asyncio
from telethon import TelegramClient

api_id = 27725997
api_hash = "f87a8f7c9e0a0d4c8c7d6c63b4d4586d"

async def main():
    async with TelegramClient("data/test_runner_session", api_id, api_hash) as client:
        dialogs = await client.get_dialogs()
        target = None
        for d in dialogs:
            if "marstest" in d.name.lower():
                target = d
                break
        if not target:
            print("Group not found")
            return
        msgs = []
        async for m in client.iter_messages(target.id, limit=15):
            msgs.append(m)
        for m in reversed(msgs):
            r_id = m.reply_to.reply_to_msg_id if m.reply_to else None
            txt = (m.text or "").replace("\n", " ")[:90]
            print(f"[{m.id}] {m.date} sender={m.sender_id} reply_to={r_id} media={bool(m.media)}: {txt}")

asyncio.run(main())
