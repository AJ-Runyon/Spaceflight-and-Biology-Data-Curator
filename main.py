import sys
from db import verify_connection
from utilities import *
from pipeline import *
from config import *
import time

def initialize_pipeline():
    """Starts up the ETL pipeline."""
    clear_screen()
    if not(os.path.exists(LOG_FILE_PATH)):
        inti_logger("Initializing the ETL pipeline for the first time.", LOG_FILE_PATH, "INFO")
    else:
        inti_logger("Initializing the ETL pipeline.", LOG_FILE_PATH, "INFO")
    # Grabs only the dataframe
    inti_logger("Extracting the mission data API urls.", LOG_FILE_PATH, "INFO")
    _, mission_df = extract_master_list()
    # Grabs only the dictionary
    mission_api_urls, _ = extract_master_list()
    inti_logger("Successfully extracted the mission data API urls. Initializing the transformation phase.", LOG_FILE_PATH, "INFO")
    # Stores the Tranformed data as a Json file
    transform_mission_index(mission_api_urls)
    # Stores the transformed dataframe as a cleaned data frame
    cleaned_df = transform_mission_index_df(mission_df) # cleaned_df, "mission urls",
    inti_logger("Successfully transformed the data. Starting the loading phase.", LOG_FILE_PATH, "INFO")
    load_df_to_psql(cleaned_df, "mission api urls", db_name, db_user, db_password, db_host, db_port)
    inti_logger("Successfully loaded the data into the database.", LOG_FILE_PATH, "INFO")

def get_mission_urls() -> list[str]:
    file_path = (
            Path(__file__).resolve().parent
            / "data"
            / "clean_missions"
            / "clean_missions_index.json"
    )
    with open(file_path, "r", encoding="utf-8") as f:
        mission_map = json.load(f)

    return list(mission_map.values())

def name_tk():
    # Grabs a list of mission urls
    mission_urls = get_mission_urls()
    frames = []
    failed_urls = []
    # Loops through the list to extract and transforms the data.
    for i, url in enumerate(mission_urls, start=1):
        try:
            # Extracts data from the associated url
            raw_df = extract_mission_data(url)
            # Backs up the extracted data
            backup_raw_df(raw_df)
            # Adds the data to a list so it can be transformed as a group.
            frames.append(transform_mission_data(raw_df))
            # Displays the data for analysis and testing
            #print(json.dumps(frames[-1].iloc[0].to_dict(), indent=2, default=str))
        except requests.exceptions.HTTPError as e:
            # Ensures that the code will continue despite an HTTPError
            print(f"Skipping {url} (HTTP {e.response.status_code})")
            inti_logger(f"Website would not let the program extract data from the following url:{url} . It was skipped. The site returned status code:{e.response.status_code}", LOG_FILE_PATH, "INFO")
            failed_urls.append((url, e.response.status_code))
        except Exception as e:
            print(f"Failed for {url}: {e}")
            inti_logger(f"Failed data extraction for {url}: {e}", LOG_FILE_PATH, "INFO")
            failed_urls.append((url, str(e)))
        finally:
            # Ensures that the loop ends and delays the next extraction to prevent overloading the severs.
            if i < len(mission_urls):
                time.sleep(DELAY)
    # TODO Add backup function

    all_missions_df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    print(f"Loaded {len(all_missions_df)} missions. Skipped {len(failed_urls)}.")
    print(all_missions_df.info())
    print(all_missions_df[["mission_identifier", "vehicle_name", "start_date", "duration_days", "people_count"]].head())



def main():
    """Starts up the program loop."""
    running = True

    try:
        while running:
            print(
                "What would you like to do?:\n\n  1. Initialize the ETL Pipeline\n  2. Query the Database\n  3. exit\n\n")
            user_input = input("Enter your choice: >").strip().lower()
            if user_input == "1":
                clear_screen()
                #  Checks the connection before running network or disk operations
                if not verify_connection():
                    print("Aborting program: database is unreachable.")
                    sys.exit(1)
                # Starts up the pipeline
                initialize_pipeline()
            elif user_input == "2":
                clear_screen()
                print("Database querying not implemented yet.")
            elif user_input == "3":
                clear_screen()
                print("Exiting...")
                running = False
                sys.exit(0)
            elif user_input == "4":
                #clear_screen()
                #mission_data = extract_mission_data("https://osdr.nasa.gov/geode-py/ws/api/mission/STS-40")
                #print(f'{mission_data}')
                name_tk()
            else:
                clear_screen()
                print("Invalid input. Please enter '1' or '2' or '3' or '4'.")

    except (KeyboardInterrupt, EOFError):
        clear_screen()
        print("Exiting...")



if __name__ == "__main__":
    main()