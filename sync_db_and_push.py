#!/usr/bin/env python3
"""
Safe Git & SQLite synchronization helper for job-hunter-agent.
1. Fetches origin/main and merges remote applications.db discoveries into local applications.db
   using strict status precedence (never downgrading local 'applied' or 'closed').
2. Stages safe tracked project files (explicitly blocking .env and cookie backups).
3. Commits local changes if needed, merges origin/main with -X ours (keeping merged DB superset),
   and pushes cleanly to origin/main without force-pushing.
"""

import datetime
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

BASE_DIR = Path("/Users/xvimnt/.local/share/job-hunter-agent")
DB_PATH = BASE_DIR / "applications.db"

STATUS_RANK = {
    "discovered": 0,
    "cover_letter_ready": 1,
    "external_ats_review": 2,
    "closed": 3,
    "applied": 4,
}

SAFE_STAGE_PATHS = [
    "applications.db",
    "ats_handlers/",
    "cover_letters/",
    "session_guard.py",
    "unified_ats_orchestrator.py",
    "multi_platform_hunter.py",
    "job_applier.py",
    "auto_batch_applier.py",
    "wttj_form_autofill.py",
    "linkedin_handler.py",
    "indeed_handler.py",
    "run_weekly_automation.sh",
    ".github/workflows/sunday_apply.yml",
    "sync_db_and_push.py",
    ".gitignore",
    "AGENTS.md",
]

FORBIDDEN_PATTERNS = (".env", "config.env", "cookies_backup.json", "browser_user_data")


def _run(cmd, check=True, capture=False):
    return subprocess.run(
        cmd,
        cwd=str(BASE_DIR),
        check=check,
        text=True,
        capture_output=capture,
    )


def merge_remote_db() -> tuple[int, int, int]:
    """Merge rows from origin/main:applications.db into local applications.db safely."""
    res = subprocess.run(
        ["git", "show", "origin/main:applications.db"],
        cwd=str(BASE_DIR),
        check=False,
        capture_output=True,
    )
    if res.returncode != 0 or not res.stdout:
        print("ℹ️ No se encontró applications.db en origin/main; omitiendo merge de BD.", flush=True)
        return (0, 0, 0)

    with tempfile.NamedTemporaryFile(suffix=".db") as tf:
        tf.write(res.stdout)
        tf.flush()

        r_conn = sqlite3.connect(tf.name)
        l_conn = sqlite3.connect(DB_PATH)
        r_cur = r_conn.cursor()
        l_cur = l_conn.cursor()

        applied_before = l_cur.execute("SELECT COUNT(*) FROM applications WHERE status='applied'").fetchone()[0]
        local_cols = [r[1] for r in l_cur.execute("PRAGMA table_info(applications)")]
        remote_cols = [r[1] for r in r_cur.execute("PRAGMA table_info(applications)")]
        common_cols = [c for c in local_cols if c in remote_cols]
        col_list = ", ".join(common_cols)
        placeholders = ", ".join("?" for _ in common_cols)

        local_map = {
            row[0]: (row[1], row[2], row[3], row[4])
            for row in l_cur.execute("SELECT id, status, applied_at, notes, cover_letter_path FROM applications")
        }

        inserted = 0
        upgraded = 0
        r_rows = r_cur.execute(f"SELECT {col_list} FROM applications").fetchall()
        idx_id = common_cols.index("id")
        idx_st = common_cols.index("status")
        idx_aa = common_cols.index("applied_at")
        idx_nt = common_cols.index("notes")
        idx_cl = common_cols.index("cover_letter_path")

        for row in r_rows:
            jid = row[idx_id]
            r_status = row[idx_st] or "discovered"
            if jid not in local_map:
                l_cur.execute(f"INSERT INTO applications ({col_list}) VALUES ({placeholders})", row)
                inserted += 1
            else:
                l_status, l_aa, l_notes, l_cl = local_map[jid]
                if STATUS_RANK.get(r_status, 0) > STATUS_RANK.get(l_status, 0):
                    l_cur.execute(
                        """
                        UPDATE applications
                        SET status = ?, applied_at = COALESCE(?, applied_at),
                            notes = COALESCE(?, notes), cover_letter_path = COALESCE(cover_letter_path, ?)
                        WHERE id = ?
                        """,
                        (r_status, row[idx_aa], row[idx_nt], row[idx_cl], jid),
                    )
                    upgraded += 1
                elif not l_cl and row[idx_cl]:
                    l_cur.execute("UPDATE applications SET cover_letter_path = ? WHERE id = ?", (row[idx_cl], jid))

        # Merge missing ats_automations rows if present in both DBs
        r_has_ats = r_cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='ats_automations'").fetchone()
        l_has_ats = l_cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='ats_automations'").fetchone()
        if r_has_ats and l_has_ats:
            ats_cols = [r[1] for r in l_cur.execute("PRAGMA table_info(ats_automations)")]
            r_ats_cols = [r[1] for r in r_cur.execute("PRAGMA table_info(ats_automations)")]
            c_ats = [c for c in ats_cols if c in r_ats_cols]
            if c_ats:
                ats_list = ", ".join(c_ats)
                ats_ph = ", ".join("?" for _ in c_ats)
                for arow in r_cur.execute(f"SELECT {ats_list} FROM ats_automations").fetchall():
                    l_cur.execute(f"INSERT OR IGNORE INTO ats_automations ({ats_list}) VALUES ({ats_ph})", arow)

        applied_after = l_cur.execute("SELECT COUNT(*) FROM applications WHERE status='applied'").fetchone()[0]
        if applied_after < applied_before:
            l_conn.rollback()
            raise RuntimeError(f"Aborting DB merge: applied count decreased ({applied_before} -> {applied_after})")

        l_conn.commit()
        l_conn.close()
        r_conn.close()
        print(f"🗄️ [SYNC DB] Merge seguro: +{inserted} filas nuevas de origin/main, {upgraded} actualizadas | applied={applied_after}", flush=True)
        return (inserted, upgraded, applied_after)


def stage_commit_merge_push():
    print("🔄 [GIT] Fetching origin...", flush=True)
    _run(["git", "fetch", "origin"])

    merge_remote_db()

    to_add = [p for p in SAFE_STAGE_PATHS if (BASE_DIR / p.rstrip("/")).exists()]
    if to_add:
        _run(["git", "add", "--", *to_add])

    staged_out = _run(["git", "diff", "--cached", "--name-only"], capture=True).stdout.splitlines()
    for path_str in staged_out:
        low = path_str.lower()
        if any(pat in low for pat in FORBIDDEN_PATTERNS):
            _run(["git", "reset", "HEAD", "--", path_str], check=False)
            raise RuntimeError(f"SECURITY ABORT: Forbidden file staged: {path_str}")

    if staged_out:
        msg = f"chore(sync): update applications.db and automation ({datetime.date.today().isoformat()})"
        _run(["git", "commit", "-m", msg])
        print(f"📝 [GIT] Commit creado con {len(staged_out)} rutas.", flush=True)
    else:
        print("ℹ️ [GIT] Sin cambios nuevos para commit local.", flush=True)

    # Merge origin/main cleanly keeping our superset merged applications.db
    merge_res = _run(["git", "merge", "--no-edit", "-X", "ours", "origin/main"], check=False, capture=True)
    if merge_res.returncode != 0:
        raise RuntimeError(f"Git merge failed:\n{merge_res.stdout}\n{merge_res.stderr}")
    if merge_res.stdout.strip():
        print(merge_res.stdout.strip(), flush=True)

    _run(["git", "push", "origin", "main"])
    print("🚀 [GIT] Push a origin/main completado con éxito.", flush=True)


if __name__ == "__main__":
    try:
        stage_commit_merge_push()
    except Exception as exc:
        print(f"❌ [SYNC ERROR] {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
