import sys
from db import verify_connection
from pipeline.load import *
from utilities import *
from pipeline import *
from config import *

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
    # Stores the Tranformed data as a json file
    transform_mission_index(mission_api_urls)
    # Stores the transformed dataframe as a cleaned data frame
    cleaned_df = transform_mission_index_df(mission_df) # cleaned_df, "mission urls",
    inti_logger("Successfully transformed the data. Starting the loading phase.", LOG_FILE_PATH, "INFO")
    load_df_to_psql(cleaned_df, "mission api urls", db_name, db_user, db_password, db_host, db_port)
    inti_logger("Successfully loaded the data into the database.", LOG_FILE_PATH, "INFO")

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
            else:
                clear_screen()
                print("Invalid input. Please enter '1' or '2' or '3'.")

    except (KeyboardInterrupt, EOFError):
        clear_screen()
        print("Exiting...")



if __name__ == "__main__":
    main()