# Telegram helper bot
import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN is not set in .env")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

OWNER_ID = int(os.getenv("OWNER_ID", "0"))
DATABASE_PATH = os.getenv("DATABASE_PATH", "bot_data.db")

DEFAULT_SETTINGS = {
    "save_messages": True,
}