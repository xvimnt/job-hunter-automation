#!/usr/bin/env python3
"""CLI Application Tracker & Reviewer for Javier Monterroso"""
import sqlite3
import sys
from pathlib import Path

DB_PATH = Path.home() / ".local" / "share" / "job-hunter-agent" / "applications.db"

def show_summary():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT status, count(*) FROM applications GROUP BY status")
    stats = dict(cur.fetchall())
    print("\n================= 📊 APPLICATION PIPELINE =================")
    print(f"Total Discovered:       {stats.get('discovered', 0) + stats.get('cover_letter_ready', 0) + stats.get('applied', 0)}")
    print(f"Cover Letters Ready:    {stats.get('cover_letter_ready', 0)}")
    print(f"Already Applied:        {stats.get('applied', 0)}")
    print("===========================================================\n")

    cur.execute("""
        SELECT company, title, contract, match_score, status, url, cover_letter_path
        FROM applications 
        WHERE status = 'cover_letter_ready'
        ORDER BY match_score DESC
        LIMIT 10
    """)
    rows = cur.fetchall()
    print("🎯 TOP READY-TO-APPLY POSITIONS:")
    for r in rows:
        print(f"- [{r[3]}% Match] {r[0]} | {r[1]} ({r[2]})")
        print(f"  Job Link: {r[5]}")
        print(f"  Letter:   {r[6]}\n")

if __name__ == "__main__":
    show_summary()
