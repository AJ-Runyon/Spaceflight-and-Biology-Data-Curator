import config
import pandas as pd
import json
import re
from pathlib import Path
from urllib.parse import unquote
import unicodedata
from typing import Optional

import utilities


def transform_mission_index(input_path: Path = config.INDEX_FILE, output_path: Path = config.CLEAN_INDEX_FILE) -> Path:
    """
    Reads the raw mission index JSON, decodes URL-encoded characters,
    normalizes whitespace in mission titles, and saves the cleaned JSON.

    :param input_path: The path to the raw mission index JSON
    :param output_path: The path to save the cleaned JSON
    :return: The path of the saved the cleaned JSON
    """
    # Ensure the clean directory exists
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Read the raw JSON data from the file
    with open(input_path, "r", encoding="utf-8") as f:
        raw_missions = json.load(f)

    cleaned_missions = {}
    for raw_title, url in raw_missions.items():
        # Decodes the URL encoding on the string key
        decoded = unquote(raw_title)
        # Replaces any underscores or multiple spaces with a single clean space
        cleaned_title = re.sub(r"[_\s]+", " ", decoded).strip()
        # sets the key name
        cleaned_missions[cleaned_title] = url

    # Save the cleaned dictionary to the clean index file
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(cleaned_missions, f, indent=2)

    return output_path

def transform_mission_index_df(mission_index_df: pd.DataFrame) -> pd.DataFrame:
    """
    Transforms the raw mission index DataFrame into a cleaned mission index DataFrame.
    :param mission_index_df: The raw mission index DataFrame
    :return: the cleaned mission index DataFrame
    """
    # Copies the dataframe
    df = mission_index_df.copy()

    # Decodes the URL encoding and clean whitespace and underscores
    df['Mission Title'] = df['Mission Title'].apply(
        lambda x: re.sub(r"[_\s]+", " ", unquote(str(x))).strip()
    )

    return df

def _extract_url_slug(value: str | None) -> str | None:
    """Extract the decoded trailing identifier from an OSDR API URL."""
    if not value or not isinstance(value, str):
        return None
    cleaned = value.strip().rstrip("/")
    if "/" in cleaned:
        return unquote(cleaned.split("/")[-1])
    return cleaned

def _extract_id_list(items: list | None, key: str) -> list[str]:
    """Flatten OSDR lists like [{'payload': 'https://.../SLS-1'}] into ['SLS-1']."""
    if not isinstance(items, list):
        return []
    ids = []
    for item in items:
        if isinstance(item, dict):
            raw = item.get(key) or next(iter(item.values()), None)
        else:
            raw = item
        slug = _extract_url_slug(raw)
        if slug and slug not in ids:
            ids.append(slug)
    return ids

def _clean_text(value: str | None) -> str | None:
    """Collapse newlines/extra spaces and fix spaces after hyphens (e.g. 'Morey- Holton')."""
    if not value or not isinstance(value, str):
        return None
    text = re.sub(r"\s+", " ", value).strip()
    text = re.sub(r"-\s+", "-", text)
    return text or None


def _clean_people(people: list | None) -> list[dict]:
    """Flatten, clean, and deduplicate associated_people by person ID (merging multiple roles)."""
    if not isinstance(people, list):
        return []

    merged: dict[str, dict] = {}
    for entry in people:
        if not isinstance(entry, dict):
            continue

        person = entry.get("person") or {}
        person_id = person.get("id")
        first = _clean_text(person.get("firstName")) or ""
        middle = _clean_text(person.get("middleName")) or ""
        last = _clean_text(person.get("lastName")) or ""
        full_name = " ".join(part for part in (first, middle, last) if part) or None

        institution = _clean_text(entry.get("institution"))
        roles = [r.strip() for r in (entry.get("roles") or []) if isinstance(r, str) and r.strip()]
        email = _clean_text(person.get("emailAddress"))
        phone = _clean_text(person.get("phone"))

        dedupe_key = person_id or f"{full_name}|{institution}"

        if dedupe_key in merged:
            # Merge additional roles for the same person without duplicates
            existing_roles = merged[dedupe_key]["roles"]
            for role in roles:
                if role not in existing_roles:
                    existing_roles.append(role)
        else:
            merged[dedupe_key] = {
                "person_id": person_id,
                "full_name": full_name,
                "institution": institution,
                "roles": roles,
                "email": email,
                "phone": phone,
            }

    return list(merged.values())


def transform_mission_data(df: pd.DataFrame) -> pd.DataFrame:
    """Clean and normalize raw OSDR mission data into an analysis-ready DataFrame."""
    if df.empty:
        return df.copy()

    cleaned = df.copy()

    # 1. Clean core text fields
    for col in ("mission_identifier", "mission_title", "mission_description"):
        if col in cleaned.columns:
            cleaned[col] = cleaned[col].apply(_clean_text)

    # 2. Parse dates and calculate mission duration
    cleaned["start_date"] = pd.to_datetime(cleaned["start_date"], errors="coerce")
    cleaned["end_date"] = pd.to_datetime(cleaned["end_date"], errors="coerce")
    cleaned["duration_days"] = (cleaned["end_date"] - cleaned["start_date"]).dt.days
    cleaned["created_at"] = pd.to_datetime(cleaned["created_at"], utc=True, errors="coerce")

    # 3. Extract vehicle name from API URL
    cleaned["vehicle_name"] = cleaned["vehicle_name"].apply(_extract_url_slug)

    # 4. Flatten nested URL lists into clean ID lists
    cleaned["associated_payloads"] = cleaned["associated_payloads"].apply(
        lambda x: _extract_id_list(x, "payload")
    )
    cleaned["associated_experiments"] = cleaned["associated_experiments"].apply(
        lambda x: _extract_id_list(x, "experiment")
    )
    cleaned["associated_studies"] = cleaned["associated_studies"].apply(
        lambda x: _extract_id_list(x, "study")
    )
    cleaned["associated_files"] = cleaned["associated_files"].apply(
        lambda x: _extract_id_list(x, "file")
    )

    # 5. Clean & deduplicate people (dropping versionInfo noise)
    cleaned["associated_people"] = cleaned["associated_people"].apply(_clean_people)
    cleaned["people_count"] = cleaned["associated_people"].apply(len)

    return cleaned

def backup_raw_df(data: pd.DataFrame) -> None:
    """
    Takes in dataframe containing the extracted raw data and puts it into a json file to backup the data in its original form.
    :param data: The dataframe containing the extracted raw data
    :return: nothing
    """
    # Ensures the correct log message is sent
    utilities.inti_logger("Starting the backup_raw_df function.", config.LOG_FILE_PATH, "INFO", "seconds")
    # Ensures that the directory exists.
    # TODO Refactor this in a way to not do this every time the function is run as this should only necessary once unless something goes seriously wrong. Things for later...
    utilities.verify_directory(config.BACKUP_DIR)
    utilities.inti_logger(f"Backing up {config.BACKUP_DIR}", config.LOG_FILE_PATH,"INFO", "seconds")
    # Takes the dataframe object and converts it into a backup file.
    # TODO Refactor this so that this function can be reused.
    # consider using Parquet over Json to  preserves exact the schemas and dtypes. Json is lossy. Parquet writes faster, and takes up a fraction of the disk space compared to Json. Will do this after the MVP has been shipped.
    data.to_json(
        config.BACKUP_EXTRACTION_FILE,
        orient="records",
        date_format="iso",
        indent=2,
    )
    utilities.inti_logger(f"Finished backing up {config.BACKUP_EXTRACTION_FILE} with the backup_raw_df function.", config.LOG_FILE_PATH, "INFO", "seconds")



# TODO Finish
def title_value_normalizer():

    pass