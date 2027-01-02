#!/usr/bin/env python3
"""
Lightweight Desktop Runner UI for Career Hub (Job Hunter + Companies).
Runs locally on the user's residential IP with an isolated Brave profile,
and syncs active CVs, newly discovered offers, and confirmed applications
to the unified FastAPI + Supabase backend.
"""

import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import scrolledtext

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from desktop_runner.sync_client import RunnerSyncClient
from sync_to_supabase import build_payload

VENV_PYTHON = str(Path(sys.executable))


class CareerHubRunnerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("WeLookForYou — Desktop Runner")
        self.root.geometry("760x520")
        self.root.configure(bg="#F7FAF5")
        self.log_q: queue.Queue[str] = queue.Queue()
        self.client = RunnerSyncClient()

        header = tk.Frame(root, bg="#004831", padx=16, pady=12)
        header.pack(fill="x")
        tk.Label(
            header,
            text="WeLookForYou — Desktop Runner",
            bg="#004831",
            fg="white",
            font=("Helvetica", 15, "bold"),
        ).pack(anchor="w")
        tk.Label(
            header,
            text=f"Backend: {self.client.api_url}",
            bg="#004831",
            fg="#D9F8E5",
            font=("Helvetica", 10),
        ).pack(anchor="w")

        btn_bar = tk.Frame(root, bg="#F7FAF5", padx=16, pady=12)
        btn_bar.pack(fill="x")

        actions = [
            ("Pull Active CVs", self.pull_config),
            ("Sync DB → Cloud", self.sync_db_to_cloud),
            ("Open Isolated Brave", self.open_brave),
            ("Run Weekly Scan", self.run_weekly_scan),
        ]
        for lbl, cmd in actions:
            tk.Button(
                btn_bar,
                text=lbl,
                command=cmd,
                bg="#004831" if "Sync" in lbl or "Scan" in lbl else "#FFFFFF",
                fg="white" if "Sync" in lbl or "Scan" in lbl else "#181C1A",
                padx=12,
                pady=6,
                relief="solid",
                bd=1,
            ).pack(side="left", padx=(0, 8))

        self.log_box = scrolledtext.ScrolledText(
            root,
            bg="#181C1A",
            fg="#D9F8E5",
            font=("Menlo", 11),
            wrap="word",
            padx=10,
            pady=10,
        )
        self.log_box.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        self.log("Ready. Runs locally with your isolated browser profile.")
        self.root.after(150, self._drain_logs)

    def log(self, msg: str) -> None:
        self.log_q.put(msg)

    def _drain_logs(self) -> None:
        while not self.log_q.empty():
            line = self.log_q.get_nowait()
            self.log_box.insert("end", line + "\n")
            self.log_box.see("end")
        self.root.after(150, self._drain_logs)

    def _bg(self, fn):
        threading.Thread(target=fn, daemon=True).start()

    def pull_config(self) -> None:
        def job():
            self.log("→ Fetching /api/runner/config ...")
            try:
                cfg = self.client.get_config()
                cvs = cfg.get("active_cvs", {})
                self.log(f"✓ Connected! Active CVs: {len(cvs)}")
                for tr, info in cvs.items():
                    self.log(f"  • [{tr.upper()}] {info.get('filename')} — {info.get('label')}")
            except Exception as e:
                self.log(f"✗ Error: {e}")
        self._bg(job)

    def sync_db_to_cloud(self) -> None:
        def job():
            self.log("→ Building payload from local SQLite DBs (CDI, Stage, Student)...")
            try:
                rows = build_payload()
                n = self.client.sync_jobs(rows)
                self.log(f"✓ Synced {n} job applications to Career Hub backend!")
            except Exception as e:
                self.log(f"✗ Sync error: {e}")
        self._bg(job)

    def open_brave(self) -> None:
        script = BASE_DIR / "launch_job_hunter_brave.sh"
        self.log(f"→ Launching isolated Brave: {script.name}")
        subprocess.Popen(["bash", str(script)], cwd=str(BASE_DIR))

    def run_weekly_scan(self) -> None:
        def job():
            script = BASE_DIR / "run_weekly_automation.sh"
            self.log(f"→ Running {script.name} ...")
            proc = subprocess.Popen(
                ["bash", str(script)],
                cwd=str(BASE_DIR),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            assert proc.stdout is not None
            for line in proc.stdout:
                self.log(line.rstrip())
            proc.wait()
            self.log(f"✓ Weekly scan finished (exit={proc.returncode})")
        self._bg(job)


def run_auto_headless() -> int:
    """Run full WeLookForYou desktop automation headless (no GUI window)."""
    client = RunnerSyncClient()
    print(f"[WeLookForYou Runner] Connecting to {client.api_url} ...", flush=True)
    try:
        cfg = client.get_config()
        cvs = cfg.get("active_cvs", {})
        print(f"[WeLookForYou Runner] Active CVs loaded: {list(cvs.keys())}", flush=True)
    except Exception as e:
        print(f"[WeLookForYou Runner] Warning: could not pull config ({e})", flush=True)

    script = BASE_DIR / "run_weekly_automation.sh"
    print(f"[WeLookForYou Runner] Executing {script} ...", flush=True)
    proc = subprocess.run(["bash", str(script)], cwd=str(BASE_DIR), check=False)
    print(f"[WeLookForYou Runner] Automation exit code: {proc.returncode}", flush=True)

    try:
        rows = build_payload()
        n = client.sync_jobs(rows)
        print(f"[WeLookForYou Runner] Synced {n} job rows to WeLookForYou cloud backend.", flush=True)
    except Exception as e:
        print(f"[WeLookForYou Runner] Sync warning: {e}", flush=True)
    return proc.returncode


if __name__ == "__main__":
    if "--auto" in sys.argv:
        raise SystemExit(run_auto_headless())
    root = tk.Tk()
    CareerHubRunnerApp(root)
    root.mainloop()
