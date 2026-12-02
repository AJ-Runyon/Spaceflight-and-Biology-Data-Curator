import config
import pandas as pd
import json
import re
from pathlib import Path
from urllib.parse import unquote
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
    Appends the extracted raw dataframe to a standard JSON array backup file.
    """
    utilities.inti_logger("Starting the backup_raw_df function.", config.LOG_FILE_PATH, "INFO", "seconds")

    #utilities.verify_directory(config.BACKUP_DIR)
    # Resolve the exact absolute path and ensure its parent folder exists
    file_path = Path(config.BACKUP_EXTRACTION_FILE).resolve()
    file_path.parent.mkdir(parents=True, exist_ok=True)

    utilities.inti_logger(f"Backing up to {file_path}", config.LOG_FILE_PATH, "INFO", "seconds")

    new_records = json.loads(data.to_json(orient="records", date_format="iso"))

    existing_records = []
    if file_path.exists() and file_path.stat().st_size > 0:
        with open(file_path, "r", encoding="utf-8") as f:
            existing_records = json.load(f)

    # Make sure these lines are NOT indented under the `if` above
    existing_records.extend(new_records)

    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(existing_records, f, indent=2)

    utilities.inti_logger(f"Finished backing up {file_path} ({len(existing_records)} total records).",
                          config.LOG_FILE_PATH, "INFO", "seconds")


# TODO Finish
def title_value_normalizer():

    pass