# Career Hub — Local Desktop Runner

Runs locally on each user's computer (residential IP + isolated Brave profile) and syncs directly with the unified Career Hub backend (`FastAPI` on Cloud Run + `Supabase`).

## Why local?
- **\$0 cloud compute** (no Playwright/Chromium inside Cloud Run).
- **Avoids datacenter bot blocks** (DataDome on SmartRecruiters, CloudFront 403 on WTTJ, LinkedIn guest walls).
- **Real-time cloud sync** via `POST /api/job-hunter/sync` and `POST /api/companies/sync` using an optional Bearer token from `POST /api/runner/tokens`.

## Run locally
```bash
chmod +x desktop_runner/launch_runner.sh
./desktop_runner/launch_runner.sh
```

## Optional auth token
Create a personal runner token from the backend (`POST /api/runner/tokens`), then set in `.env`:
```env
CAREER_HUB_API_URL=https://french-startup-outreach-crm-api-500562201021.europe-west9.run.app
RUNNER_TOKEN=jh_...
```

## Package as a desktop installer (`.app`/`.dmg` or `.exe`)
```bash
pip install pyinstaller
pyinstaller --windowed --name "CareerHubRunner" desktop_runner/runner_app.py
```
Distribute the built archive via GitHub Releases (free).
