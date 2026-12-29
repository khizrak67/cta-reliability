# =====================================================================
# Build the database from the CSV files
# When GitHub runs the collector, each check is saved as a small CSV file
# in the data folder. This script gathers ALL those files into one fresh
# database (cta_all.db), ready for SQL and analysis.
# Run it with:  python build_db.py     (after "git pull" to get the newest files)
# =====================================================================

import csv                     # tool to read CSV files
import glob                    # tool to find files by pattern (like "every .csv in data")
import os                      # tool to work with files and folders
import sqlite3                 # tool to make and use a database file

DATA_DIR = "data"              # where the CSV files live
DB_FILE = "cta_all.db"         # new database built from ALL the CSV files


def main():
    files = sorted(glob.glob(os.path.join(DATA_DIR, "*", "*.csv")))  # every CSV in every day folder
    if not files:
        print("No CSV files found in the data folder yet.")
        return

    if os.path.exists(DB_FILE):            # old copy there? throw it away, build fresh
        os.remove(DB_FILE)
    conn = sqlite3.connect(DB_FILE)        # make new empty database

    total = 0
    for path in files:                     # open each CSV file, one by one
        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.reader(f)         # reader = eyes that read rows split by commas
            header = next(reader)          # first line = column names
            if total == 0 and not conn.execute(
                "SELECT name FROM sqlite_master WHERE name='arrivals'").fetchone():
                cols = ", ".join(f"{c} TEXT" for c in header)   # make table with the same columns
                conn.execute(f"CREATE TABLE arrivals ({cols})")
            slots = ", ".join("?" for _ in header)              # one ? per column
            rows = list(reader)                                 # rest of the lines = trains
            conn.executemany(f"INSERT INTO arrivals VALUES ({slots})", rows)
            total += len(rows)

    conn.commit()                          # save for real
    conn.close()
    print(f"Built {DB_FILE}: {total} rows from {len(files)} files")


if __name__ == "__main__":
    main()
