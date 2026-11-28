import io
import os
import subprocess
import pandas as pd
import shutil


def load_df_to_psql(df: pd.DataFrame, table_name: str, db_name: str, user: str, password: str, host: str = "localhost", port: int = 5432, schema: str = "public",
    psql_path: str | None = None,) -> None:
    """
    :param df: The pandas dataframe to be loaded into the database
    :param table_name: The name of the table to be loaded into the database
    :param db_name: the name of the database to be loaded into the database
    :param user: the username to be used to connect to the database
    :param password: the password to be used to connect to the database
    :param host: the host to be used to connect to the database
    :param port: the port to be used to connect to the database
    :param schema: the schema to be used to connect to the database
    """
    # Resolve psql executable from PATH or fall back to standard Windows install path
    executable = (
            psql_path
            or shutil.which("psql")
            or r"C:\Program Files\PostgreSQL\19\bin\psql.exe"
    )
    if not os.path.isfile(executable):
        raise FileNotFoundError(
            f"psql executable not found at '{executable}'. "
            "Pass the full path via psql_path or add PostgreSQL's bin folder to PATH."
        )

    # creates a temporary file for the data
    csv_buffer = io.StringIO()

    # converts the dataframe to a cvs file
    df.to_csv(csv_buffer, index=False, header=False, na_rep="\\N")

    # Ensures the pointer is at the very begging of the file
    csv_buffer.seek(0)

    # Goes through the dataframe and  stores the data in columns
    columns = ", ".join(f'"{col}"' for col in df.columns)

    # Bypasses the slow insert statement and makes the bulk import of data faster.
    copy_sql = (
        f'COPY "{schema}"."{table_name}" ({columns}) '
        f"FROM STDIN WITH (FORMAT CSV, NULL '\\N')"
    )

    # Gives access to the PostgreSQL stream.
    cmd = [
        executable,
        "-h", host,
        "-p", str(port),
        "-U", user,
        "-d", db_name,
        "-w",  # Never prompt for a password interactively
        "-X",  # Ignore any local .psqlrc file
        "-v", "ON_ERROR_STOP=1",  # Fail immediately if SQL throws an error
        "-c", copy_sql,
    ]

    # securely stores the env file data for later use
    env = os.environ.copy()
    # grabs the password
    env["PGPASSWORD"] = str(password)
    env["PGCONNECT_TIMEOUT"] = "10"

    # ensures that if the bulk import fails that the script stops immediately and logs the exact database error
    try:
        # launches the psql process defined in cmd
        result = subprocess.run(
            cmd,
            # Grabs the string from the csv_buffer and feeds it into the psql input
            input=csv_buffer.getvalue(),
            # Tells the the system to handle the data as python strings rather than raw bytes
            text=True,
            encoding="utf-8",
            # Passes the authentication data
            env=env,
            # intercepts the psql output and errors so python can inspect them. Necessary in case an error occurs.
            capture_output=True,
            # Raises an error if PostgresSQL exits with any non zero status code
            check=True,
            timeout=30,
        )
        print(result.stdout)
    except subprocess.TimeoutExpired as e:
        raise RuntimeError(
            f"psql timed out.\nSTDOUT: {e.stdout}\nSTDERR: {e.stderr}"
        ) from e
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"psql COPY failed:\n{e.stderr}") from e