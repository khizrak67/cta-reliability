# =====================================================================
# Health check (Dec 26)
# Question this answers: "Is my collector still working?"
# It looks in cta.db and shows, for each day:
#   - how many checks ran (one check = one run of fetch_arrivals.py)
#   - how many train rows were saved
# Then it warns you if the newest data is too old (collector probably stopped).
# Run it with:  python health_check.py
# =====================================================================

import sqlite3                           # tool to read the database
from datetime import datetime, timedelta # tools for "what time is it" and "how long ago"

DB_FILE = "cta.db"                       # same database the collector writes to
MAX_GAP_MINUTES = 30                     # newest data older than this = warning


def main():
    conn = sqlite3.connect(DB_FILE)      # open database

    # Ask the database: per day, how many checks and how many rows?
    # substr(collected_at, 1, 10) = first 10 letters of the time = the date, like "2026-12-27"
    # COUNT(DISTINCT collected_at) = how many different check times = how many runs
    # COUNT(*) = how many rows in total
    rows = conn.execute("""
        SELECT substr(collected_at, 1, 10) AS day,
               COUNT(DISTINCT collected_at) AS checks,
               COUNT(*)                     AS train_rows
        FROM arrivals
        GROUP BY day
        ORDER BY day
    """).fetchall()                      # fetchall = give me every answer line as a list

    if not rows:                         # table empty?
        print("No data yet. Run fetch_arrivals.py first.")
        conn.close()
        return

    # Print a small table, one line per day
    print(f"{'Day':<12} {'Checks':>7} {'Train rows':>11}")
    for day, checks, train_rows in rows:
        print(f"{day:<12} {checks:>7} {train_rows:>11}")

    # When was the newest check?
    newest = conn.execute("SELECT MAX(collected_at) FROM arrivals").fetchone()[0]
    conn.close()                         # done with database

    newest_time = datetime.fromisoformat(newest)          # text -> real time
    gap = datetime.now() - newest_time                    # how long ago was that?
    minutes_ago = int(gap.total_seconds() // 60)

    print(f"\nNewest check: {newest} ({minutes_ago} min ago)")
    if gap > timedelta(minutes=MAX_GAP_MINUTES):          # too old?
        print(f"WARNING: no new data for over {MAX_GAP_MINUTES} minutes. Is the collector still running?")
    else:
        print("OK: collector looks alive.")


if __name__ == "__main__":
    main()
