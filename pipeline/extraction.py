"""
extraction.py - Contains the extraction functions for the program.
"""
import requests
import config
import json
import pandas as pd
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import quote, unquote
from bs4 import BeautifulSoup

def _extract_first_paragraph(html: str) -> str:
    """Parse Wikipedia HTML with BeautifulSoup and return the first substantive paragraph."""
    soup = BeautifulSoup(html, "html.parser")
    content = soup.find("div", class_="mw-parser-output") or soup.find(
        id="mw-content-text"
    )
    if not content:
        return ""

    for p in content.find_all("p", recursive=False):
        for sup in p.find_all("sup"):
            sup.decompose()
        text = p.get_text(" ", strip=True)
        if len(text) > 50:
            return text

    return ""

def _scrape_wikipedia_wayback_summary(
    mission_title: str, timeout: int = 15
) -> str:
    """Fetch a summary for the mission title from Wikipedia via the Wayback Machine.
    Uses BeautifulSoup to parse Wayback snapshots, falling back to the Wikimedia REST API.
    """
    if not mission_title:
        return ""

    try:
        clean_title = mission_title.replace(" ", "_")
        target_wiki_url = f"https://en.wikipedia.org/wiki/{quote(clean_title)}"

        wayback_api_url = (
            f"https://archive.org/wayback/available?url={target_wiki_url}"
        )
        wb_resp = requests.get(
            wayback_api_url, headers=config.HEADERS, timeout=timeout
        )

        if wb_resp.status_code == 200:
            wb_data = wb_resp.json()
            closest_snapshot = (
                wb_data.get("archived_snapshots", {})
                .get("closest", {})
                .get("url")
            )

            if closest_snapshot:
                page_resp = requests.get(
                    closest_snapshot, headers=config.HEADERS, timeout=timeout
                )
                if page_resp.status_code == 200:
                    summary = _extract_first_paragraph(page_resp.text)
                    if summary:
                        return summary

        wiki_rest_url = (
            f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote(clean_title)}"
        )
        direct_resp = requests.get(
            wiki_rest_url, headers=config.HEADERS, timeout=timeout
        )
        if direct_resp.status_code == 200:
            return direct_resp.json().get("extract", "")

    except Exception:
        return ""

    return ""



def extract_mission_data(mission_api_url: str) -> pd.DataFrame:
    """Extracts raw mission data from the OSDR API and scrapes the Wikipedia for any mission description associated with the mission.

    :parameter: mission_api_url: The OSDR API URL
    :return: A Pandas DataFrame containing the raw mission data.
    """
    response = requests.get(
        mission_api_url, headers=config.HEADERS, timeout=20
    )
    response.raise_for_status()
    data = response.json()

    mission_payload = (
        data.get("mission")
        if isinstance(data, dict) and "mission" in data
        else data
    )

    # 1. Identifiers and Title
    mission_identifier = mission_payload.get("identifier") or mission_payload.get("id")
    raw_title = (
        mission_payload.get("title")
        or mission_payload.get("missionTitle")
        or mission_identifier
        or unquote(mission_api_url.rstrip("/").split("/")[-1])
    )

    # 2. Mission Dates
    start_date = mission_payload.get("startDate") or mission_payload.get("start_date")
    end_date = mission_payload.get("endDate") or mission_payload.get("end_date")

    # 3. Vehicle (handles both string and nested dict formats)
    vehicle_raw = mission_payload.get("vehicle")
    if isinstance(vehicle_raw, dict):
        vehicle_name = (
            vehicle_raw.get("identifier")
            or vehicle_raw.get("name")
            or vehicle_raw.get("vehicle")
        )
    else:
        vehicle_name = vehicle_raw

    # 4. People & Contacts
    people_involved = mission_payload.get("people") or []
    contacts = mission_payload.get("contacts") or []

    # 5. Payloads, Experiments, Studies (nested under "parents" in OSDR), and Files
    parents = mission_payload.get("parents") or {}
    payloads = (
        parents.get("payload")
        or parents.get("payloads")
        or mission_payload.get("payloads")
        or []
    )
    experiments = (
        parents.get("experiment")
        or parents.get("experiments")
        or mission_payload.get("experiments")
        or []
    )
    studies = (
        parents.get("study")
        or parents.get("studies")
        or mission_payload.get("studies")
        or []
    )
    files = mission_payload.get("files") or []

    # 6. Mission Summary from Wikipedia (with OSDR fallback)
    mission_description = _scrape_wikipedia_wayback_summary(raw_title)
    if not mission_description:
        mission_description = (
            mission_payload.get("description")
            or mission_payload.get("missionDescription")
            or ""
        )

    # 7. UTC Timestamp & DataFrame Assembly
    record = {
        "mission_identifier": mission_identifier,
        "mission_title": raw_title,
        "start_date": start_date,
        "end_date": end_date,
        "vehicle_name": vehicle_name,
        "associated_contacts": contacts,
        "associated_people": people_involved,
        "associated_payloads": payloads,
        "associated_experiments": experiments,
        "associated_studies": studies,
        "associated_files": files,
        "mission_description": mission_description,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    return pd.DataFrame([record])

def extract_master_list(index_url: str = config.MISSIONS_INDEX_URL, output_path: Path = config.INDEX_FILE) -> tuple[Path, pd.DataFrame]:
    """
    Extracts a json of all the missions from OSDR with the API urls and their mission titles as messy data.

    :param index_url: The API URL for mission urls
    :param output_path: The path to save the json
    :return: The path of the saved the json
    """
    # Ensures the folder exists for the output.
    output_path.parent.mkdir(parents=True, exist_ok=True)
    # Sends a GET request to the sever
    response = requests.get(index_url, headers=config.HEADERS, timeout=20)
    # For when the server returns a failure status code
    response.raise_for_status()
    # Stores the data as a json
    index_data = response.json()
    # print(index_data)
    # Attach the keys to the URL where the keys are the mission titles (uncleaned)
    missions_map = {}
    for entry in index_data.get("data", []):
        mission_url = entry.get("mission")
        if mission_url:
            # Extracts the mission title from the end of the URL (e.g., "STS-135" or "SpaceX-12")
            mission_title = mission_url.rstrip("/").split("/")[-1]
            missions_map[mission_title] = mission_url

    # Creates the output file
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(missions_map, f, indent=2)

    # stores the dictionary keys as row labels
    index_df = pd.DataFrame.from_dict(missions_map, orient='index')
    # Moves the keys into regular columns
    index_df = index_df.reset_index().rename(columns={'index': 'Mission Title', 0: 'API URL'})
    #print(index_df)
    return output_path, index_df

