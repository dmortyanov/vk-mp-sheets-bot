import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")

VK_TOKEN = os.getenv("VK_TOKEN", "").strip()
OWNER_ID = int(os.getenv("OWNER_ID", "0"))
DEFAULT_PEER_ID = int(os.getenv("DEFAULT_PEER_ID", "0"))

GOOGLE_SERVICE_ACCOUNT_FILE = os.getenv(
    "GOOGLE_SERVICE_ACCOUNT_FILE", 
    str(BASE_DIR / "credentials.json")
).strip()
GOOGLE_SPREADSHEET_ID = os.getenv("GOOGLE_SPREADSHEET_ID", "").strip()

raw_prefixes = os.getenv("COMMAND_PREFIXES", "/,!")
COMMAND_PREFIXES = tuple(p.strip() for p in raw_prefixes.split(",") if p.strip()) or ("/", "!")

DATABASE_PATH = str(BASE_DIR / "bot.db")

