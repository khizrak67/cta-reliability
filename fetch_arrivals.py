# =====================================================================
# CTA collector (Dec 26 version)
# What this script does, every time you run it:
#   1. Ask CTA for the next train arrivals at our station(s)
#   2. Save every train as one row in the database (cta.db)
#   3. ALSO save this check as a small CSV file in the data folder
#      (GitHub keeps these files, so data survives when GitHub runs the script)
#   4. If anything goes wrong, write it in collector.log and stop nicely
#      (no crash, so the next run can try again)
# Run it with:  python fetch_arrivals.py
# =====================================================================

# ---------- Bring tools into cave ----------
import os                      # os = tool to read secret stuff stored on computer
import csv                     # csv = tool to write spreadsheet-like text files
import sqlite3                 # sqlite3 = tool to make and use a database file (built into Python)
import logging                 # logging = tool to write a diary of what happened (collector.log)
from datetime import datetime  # datetime = tool to know what time it is now
from zoneinfo import ZoneInfo  # ZoneInfo = tool to say "use Chicago time" (GitHub's computers use a different clock zone)
import requests                # requests = tool to talk to websites (send message, get answer)
from dotenv import load_dotenv # load_dotenv = tool that opens the .env drawer

# ---------- Settings (change these, not the code below) ----------
URL = "http://lapi.transitchicago.com/api/1.0/ttarrivals.aspx"  # CTA's door. Knock here for train times.
DB_FILE = "cta.db"             # name of database file
LOG_FILE = "collector.log"     # name of diary file
DATA_DIR = "data"              # folder for the small CSV files (one per check)
CHICAGO = ZoneInfo("America/Chicago")  # CTA's times are Chicago time, so ours should be too
COLUMNS = [                    # column names, same order as the database table
    "collected_at", "station_id", "station_name", "stop_id", "stop_desc",
    "run_number", "route", "destination", "direction", "predicted_at",
    "arrival_time", "is_approaching", "is_scheduled", "is_delayed",
    "is_fault", "lat", "lon",
]
STATIONS = {                   # which stations to check. Key = mapid, value = name (just for us to read)
    "40380": "Clark/Lake",     # want more stations later? add a line like "12345": "Name",
}

# ---------- Set up the diary (log) ----------
logging.basicConfig(
    filename=LOG_FILE,                                  # write diary into this file
    level=logging.INFO,                                 # write normal news AND problems
    format="%(asctime)s | %(levelname)s | %(message)s", # each line: time | INFO/ERROR | message
)
# Diary also shows on screen, so you see it while running
logging.getLogger().addHandler(logging.StreamHandler())


def get_api_key():
    """Open .env drawer and grab the key. No key = stop, nothing else can work."""
    load_dotenv()                            # open .env drawer
    key = os.getenv("CTA_API_KEY")           # grab key from drawer
    if not key:                              # no key found?
        logging.error("No CTA_API_KEY found in .env. Stopping.")
        raise SystemExit(1)                  # stop script. 1 = "something went wrong"
    return key                               # give key back


def setup_database():
    """Open (or make) the database file and make the table if it is not there yet."""
    conn = sqlite3.connect(DB_FILE)          # connect to cta.db. No file? Python makes a new one.
    conn.execute("""
        CREATE TABLE IF NOT EXISTS arrivals (
            collected_at   TEXT,     -- when OUR script ran (our clock)
            station_id     TEXT,     -- staId
            station_name   TEXT,     -- staNm
            stop_id        TEXT,     -- stpId
            stop_desc      TEXT,     -- stpDe
            run_number     TEXT,     -- rn  (train ID!)
            route          TEXT,     -- rt
            destination    TEXT,     -- destNm
            direction      TEXT,     -- trDr
            predicted_at   TEXT,     -- prdt (CTA's clock)
            arrival_time   TEXT,     -- arrT
            is_approaching TEXT,     -- isApp
            is_scheduled   TEXT,     -- isSch
            is_delayed     TEXT,     -- isDly
            is_fault       TEXT,     -- isFlt
            lat            TEXT,     -- lat
            lon            TEXT      -- lon
        )
    """)
    conn.commit()                            # save for real
    return conn                              # give open database back


def fetch_station(api_key, mapid):
    """Ask CTA for one station. Give back the list of trains, or None if something broke."""
    params = {
        "key": api_key,        # show CTA our key
        "mapid": mapid,        # which station
        "outputType": "JSON",  # answer in JSON. Capital T matters!
    }

    # Try to knock on CTA's door. Many things can go wrong here, so we catch them.
    try:
        response = requests.get(URL, params=params, timeout=10)  # wait max 10 seconds
        response.raise_for_status()   # status not 200-ish (like 500 or 404)? treat as error
        data = response.json()        # answer -> Python dictionary
    except requests.exceptions.Timeout:
        logging.error(f"Station {mapid}: CTA took too long (timeout). Skipping this run.")
        return None
    except requests.exceptions.RequestException as e:
        # catches: no internet, bad status code, connection broken, etc.
        logging.error(f"Station {mapid}: request failed: {e}")
        return None
    except ValueError:
        # answer was not real JSON (CTA sent something weird)
        logging.error(f"Station {mapid}: answer was not valid JSON.")
        return None

    ctatt = data.get("ctatt", {})             # outer box. .get = "give me it, or {} if missing" (no crash)

    # Status 200 only means "CTA heard us". Real success is errCd == "0".
    if ctatt.get("errCd") != "0":
        logging.error(f"Station {mapid}: CTA error {ctatt.get('errCd')} - {ctatt.get('errNm')}")
        return None

    trains = ctatt.get("eta", [])             # list of trains. Missing? use empty list (late night = maybe no trains)
    if isinstance(trains, dict):              # just in case: one single train might come as a box, not a list
        trains = [trains]                     # put it inside a list so the loop still works
    return trains


def make_rows(trains, collected_at):
    """Turn CTA's train boxes into simple rows (17 values each, same order as COLUMNS)."""
    rows = []                                 # empty bag. We fill it, then save all at once.
    for train in trains:                      # look at each train, one by one
        rows.append((                         # one row = 17 values, same order as the table columns
            collected_at,                     # when we checked (our clock)
            train.get("staId"),               # station id
            train.get("staNm"),               # station name
            train.get("stpId"),               # platform id
            train.get("stpDe"),               # platform words
            train.get("rn"),                  # train ID
            train.get("rt"),                  # line (G, Blue, Pink...)
            train.get("destNm"),              # going where
            train.get("trDr"),                # direction code
            train.get("prdt"),                # when CTA made the guess
            train.get("arrT"),                # when CTA thinks it arrives
            train.get("isApp"),               # approaching? 1 = yes
            train.get("isSch"),               # timetable guess, not live? 1 = yes
            train.get("isDly"),               # CTA says delayed? 1 = yes
            train.get("isFlt"),               # possible bad data? 1 = yes
            train.get("lat"),                 # where on map (up/down)
            train.get("lon"),                 # where on map (left/right)
        ))
    return rows                               # give the bag of rows back


def save_to_database(conn, rows):
    """Put every row into the database table. Give back how many rows were added."""
    # Put whole bag in table at once. 17 ? = 17 empty slots, filled in order. Safe with O'Hare's ' too.
    conn.executemany(
        "INSERT INTO arrivals VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()                             # save for real
    return len(rows)                          # how many rows we added


def save_to_csv(rows, collected_at):
    """Save this check as one small CSV file: data/2026-12-28/arrivals_230512.csv"""
    if not rows:                              # no trains (late night)? nothing to save
        return None
    day = collected_at[:10]                   # first 10 letters = date, like "2026-12-28"
    clock = collected_at[11:19].replace(":", "")  # time part, like "23:05:12" -> "230512"
    folder = os.path.join(DATA_DIR, day)      # data/2026-12-28
    os.makedirs(folder, exist_ok=True)        # make folder. Already there? fine, no error.
    path = os.path.join(folder, f"arrivals_{clock}.csv")
    with open(path, "a", newline="", encoding="utf-8") as f:  # "a" = add to end (two stations same second = same file)
        writer = csv.writer(f)                # csv writer = pen that writes rows with commas
        if f.tell() == 0:                     # file is brand new (empty)?
            writer.writerow(COLUMNS)          # first line = column names
        writer.writerows(rows)                # then all the train rows
    return path


def main():
    """The whole job, start to end."""
    api_key = get_api_key()                                        # 1. get key
    conn = setup_database()                                        # 2. open database
    collected_at = datetime.now(CHICAGO).strftime("%Y-%m-%dT%H:%M:%S")  # 3. ONE Chicago time stamp for this whole check

    total = 0                                                      # count rows added this run
    try:
        for mapid, name in STATIONS.items():                       # 4. check each station
            trains = fetch_station(api_key, mapid)
            if trains is None:                                     # something broke for this station
                continue                                           # skip it, try next station
            rows = make_rows(trains, collected_at)                 # 5. turn trains into rows
            added = save_to_database(conn, rows)                   # 6. save to database
            csv_path = save_to_csv(rows, collected_at)             # 7. save to small CSV file
            total += added
            # Show one neat line per train on screen (same as before)
            for train in trains:
                print(f"{train.get('rt')} | {train.get('destNm')} | run {train.get('rn')} | "
                      f"predicted {train.get('prdt')} | arrives {train.get('arrT')}")
            logging.info(f"{name} ({mapid}): saved {added} trains (csv: {csv_path})")
    except (sqlite3.Error, OSError) as e:
        logging.error(f"Saving problem: {e}")                     # database or file broke? write it down
    finally:
        conn.close()                                               # always close database, even after a problem

    logging.info(f"Run finished. {total} rows added at {collected_at}")


# Only run main() when we start THIS file directly (python fetch_arrivals.py)
if __name__ == "__main__":
    main()
