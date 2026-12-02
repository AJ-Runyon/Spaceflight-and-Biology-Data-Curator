"""
onfig.py - Configuration settings for the program.
"""
from pathlib import Path
import os
from dotenv import load_dotenv

# Sets the location of the raw, transformed, and loaded data
DATA_DIR = Path("./data")
RAW_DIR = Path("data/raw_missions")
CLEAN_DIR = Path("data/clean_missions")

# Sets the directory for raw and clean mission index JSONs
INDEX_FILE = RAW_DIR / "all_missions_index.json"
CLEAN_INDEX_FILE = CLEAN_DIR / "clean_missions_index.json"

# Sets the directory for the backups
BACKUP_DIR = DATA_DIR / "/backups"
BACKUP_EXTRACTION_FILE = BACKUP_DIR / "extracted_missions.json"

# Sets the API url for OSDR mission data
MISSIONS_INDEX_URL = "https://osdr.nasa.gov/geode-py/ws/api/missions"

# Load variables from .env into os.environ
load_dotenv()

# Retrieve the  env values
db_host = os.getenv("DB_HOST")
db_port = os.getenv("DB_PORT", "5432")  # Optional fallback default
db_name = os.getenv("DB_NAME")
db_user = os.getenv("DB_USER")
db_password = os.getenv("DB_PASSWORD")

# Sets the delay for API requests
DELAY: float = 0.3

LOG_FILE_PATH = "Log.json"

# For politeness
HEADERS = {
    "User-Agent": "Spaceflight-Biology-Data-Curator 0.0.1 (GitHub: AJ-Runyon)"
}