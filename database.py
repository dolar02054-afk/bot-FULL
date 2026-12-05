# Telegram helper bot — database layer
import aiosqlite
import json
from config import DATABASE_PATH, DEFAULT_SETTINGS


async def init_db():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                settings TEXT NOT NULL,
                ghost_chat_id INTEGER,
                business_connection_id TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS muted (
                owner_id INTEGER,
                target_id INTEGER,
                PRIMARY KEY (owner_id, target_id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS mute_notices (
                owner_id INTEGER,
                target_id INTEGER,
                chat_id INTEGER,
                message_id INTEGER,
                PRIMARY KEY (owner_id, target_id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS known_chats (
                owner_id INTEGER,
                chat_id INTEGER,
                title TEXT,
                last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (owner_id, chat_id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS nomute_chats (
                owner_id INTEGER,
                chat_id INTEGER,
                PRIMARY KEY (owner_id, chat_id)
            )
        """)
        await db.commit()


async def get_user(user_id: int) -> dict | None:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM users WHERE user_id = ?", (user_id,)
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                return {
                    "user_id": row["user_id"],
                    "settings": json.loads(row["settings"]),
                    "ghost_chat_id": row["ghost_chat_id"],
                    "business_connection_id": row["business_connection_id"],
                }
    return None


async def ensure_user(user_id: int) -> dict:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, settings) VALUES (?, ?)",
            (user_id, json.dumps(DEFAULT_SETTINGS)),
        )
        await db.commit()
    return await get_user(user_id)


async def update_settings(user_id: int, settings: dict):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE users SET settings = ? WHERE user_id = ?",
            (json.dumps(settings), user_id),
        )
        await db.commit()


async def set_ghost_chat(user_id: int, chat_id: int | None):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE users SET ghost_chat_id = ? WHERE user_id = ?",
            (chat_id, user_id),
        )
        await db.commit()


async def set_business_connection(user_id: int, connection_id: str | None):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE users SET business_connection_id = ? WHERE user_id = ?",
            (connection_id, user_id),
        )
        await db.commit()


async def is_muted(owner_id: int, target_id: int) -> bool:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT 1 FROM muted WHERE owner_id = ? AND target_id = ?",
            (owner_id, target_id),
        ) as cursor:
            return await cursor.fetchone() is not None


async def add_mute(owner_id: int, target_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO muted (owner_id, target_id) VALUES (?, ?)",
            (owner_id, target_id),
        )
        await db.commit()


async def remove_mute(owner_id: int, target_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "DELETE FROM muted WHERE owner_id = ? AND target_id = ?",
            (owner_id, target_id),
        )
        await db.execute(
            "DELETE FROM mute_notices WHERE owner_id = ? AND target_id = ?",
            (owner_id, target_id),
        )
        await db.commit()


async def get_muted_list(owner_id: int) -> list[int]:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT target_id FROM muted WHERE owner_id = ?", (owner_id,)
        ) as cursor:
            rows = await cursor.fetchall()
            return [r[0] for r in rows]


async def save_mute_notice(owner_id: int, target_id: int, chat_id: int, message_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO mute_notices (owner_id, target_id, chat_id, message_id) VALUES (?, ?, ?, ?)",
            (owner_id, target_id, chat_id, message_id),
        )
        await db.commit()


async def get_all_users() -> list[dict]:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users") as cursor:
            rows = await cursor.fetchall()
            result = []
            for row in rows:
                result.append({
                    "user_id": row["user_id"],
                    "settings": json.loads(row["settings"]),
                    "ghost_chat_id": row["ghost_chat_id"],
                    "business_connection_id": row["business_connection_id"],
                })
            return result


async def remember_chat(owner_id: int, chat_id: int, title: str):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            """INSERT INTO known_chats (owner_id, chat_id, title, last_seen)
               VALUES (?, ?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(owner_id, chat_id) DO UPDATE SET
                 title = excluded.title,
                 last_seen = CURRENT_TIMESTAMP""",
            (owner_id, chat_id, title),
        )
        await db.commit()


async def get_known_chats(owner_id: int) -> list[dict]:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT chat_id, title FROM known_chats WHERE owner_id = ? ORDER BY last_seen DESC LIMIT 20",
            (owner_id,),
        ) as cursor:
            rows = await cursor.fetchall()
            return [{"chat_id": r["chat_id"], "title": r["title"]} for r in rows]


async def add_nomute(owner_id: int, chat_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO nomute_chats (owner_id, chat_id) VALUES (?, ?)",
            (owner_id, chat_id),
        )
        await db.commit()


async def remove_nomute(owner_id: int, chat_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "DELETE FROM nomute_chats WHERE owner_id = ? AND chat_id = ?",
            (owner_id, chat_id),
        )
        await db.commit()


async def is_nomute(owner_id: int, chat_id: int) -> bool:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT 1 FROM nomute_chats WHERE owner_id = ? AND chat_id = ?",
            (owner_id, chat_id),
        ) as cursor:
            return await cursor.fetchone() is not None
def back_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="◀️ Назад", callback_data="back_main"))
    return builder.as_markup()