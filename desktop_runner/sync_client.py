#!/usr/bin/env python3
"""
HTTP client connecting the local Desktop Runner to the unified Career Hub backend
(Cold Reach CRM FastAPI on Cloud Run + Supabase).
"""

import os
from pathlib import Path
from typing import Any, Dict, List, Optional
import httpx

DEFAULT_API_URL = "https://french-startup-outreach-crm-api-500562201021.europe-west9.run.app"
BASE_DIR = Path(__file__).resolve().parent.parent


def _load_env() -> None:
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


class RunnerSyncClient:
    def __init__(self, api_url: Optional[str] = None, token: Optional[str] = None):
        _load_env()
        self.api_url = (api_url or os.environ.get("CAREER_HUB_API_URL") or DEFAULT_API_URL).rstrip("/")
        self.token = (token or os.environ.get("RUNNER_TOKEN") or "").strip()

    def _headers(self) -> Dict[str, str]:
        h = {"Content-Type": "application/json"}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        return h

    def get_config(self) -> Dict[str, Any]:
        with httpx.Client(timeout=20) as client:
            r = client.get(f"{self.api_url}/api/runner/config", headers=self._headers())
            r.raise_for_status()
            return r.json()

    def sync_jobs(self, items: List[Dict[str, Any]], batch_size: int = 100) -> int:
        if not items:
            return 0
        total = 0
        with httpx.Client(timeout=30) as client:
            for i in range(0, len(items), batch_size):
                batch = items[i : i + batch_size]
                r = client.post(
                    f"{self.api_url}/api/job-hunter/sync",
                    headers=self._headers(),
                    json={"items": batch},
                )
                r.raise_for_status()
                total += int(r.json().get("upserted", len(batch)))
        return total

    def sync_companies(self, items: List[Dict[str, Any]], batch_size: int = 50) -> int:
        if not items:
            return 0
        total = 0
        with httpx.Client(timeout=30) as client:
            for i in range(0, len(items), batch_size):
                batch = items[i : i + batch_size]
                r = client.post(
                    f"{self.api_url}/api/companies/sync",
                    headers=self._headers(),
                    json={"items": batch},
                )
                r.raise_for_status()
                total += int(r.json().get("upserted", len(batch)))
        return total

    def mark_applied(
        self,
        track: str,
        job_id: str,
        company: str = "",
        title: str = "",
        url: str = "",
        notes: str = "",
    ) -> int:
        return self.sync_jobs(
            [
                {
                    "track": track,
                    "id": job_id,
                    "company": company,
                    "title": title,
                    "url": url,
                    "status": "applied",
                    "blocker": "none",
                    "notes": notes,
                }
            ]
        )
