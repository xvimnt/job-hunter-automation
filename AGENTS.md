# Job Hunter Agent — Operational Playbook

## Runtime Environment
- Always use the project Playwright virtualenv:
  `/Users/xvimnt/.local/share/mcp-servers/wttj-mcp/.venv/bin/python`
- Working directory: `/Users/xvimnt/.local/share/job-hunter-agent`
- Database: `/Users/xvimnt/.local/share/job-hunter-agent/applications.db`

## Browser Execution & Focus Discipline
- **Headless-first rule**: Run Playwright with `headless=True` and `--headless=new` by default (`HEADLESS=1` in `unified_ats_orchestrator.py`) so macOS desktop focus and Spaces are never stolen during automated runs.
- Enforce **1 single browser tab/window** inside `browser_user_data` (absorb or close popup/new tabs immediately).
- Only open a visible browser window (`headless=False`) when manual human login is strictly required — never call `page.bring_to_front()` so desktop focus is not forcefully hijacked.

## Session Management & Security
- Weekly pre-flight runs via `session_guard.py` (Phase 1 headless check; Phase 2 opens a visible window ONLY for expired manual portals, alerting via macOS notification).
- **Never** extract cookies from the user's personal Brave browser or macOS Keychain.
- Session cookie backups are saved as `*_cookies_backup.json` (gitignored) and restored automatically at runtime by `load_saved_session_cookies()` (which auto-discovers all `workday_*_cookies_backup.json` files).
- **Never** commit `.env`, `config.env`, `*_cookies_backup.json`, or `browser_user_data/`.

## Workday (`*.myworkdayjobs.com`) Automation
- `ats_handlers/myworkdayjobs.py` (`MyWorkdayJobsHandler`) handles all `*.myworkdayjobs.com` tenants automatically without manual login prompts (`session_guard.py` excludes `WORKDAY_PORTALS` by default unless `--include-workday` or `--portals` is passed).
- Uses `WORKDAY_EMAIL` and `WORKDAY_PASSWORD` from `.env` (`chmod 600`, gitignored) to auto sign in or auto-create accounts, saving `workday_<slug>_cookies_backup.json`.
- Key DOM rules learned:
  - Click `[data-automation-id='SignInWithEmailButton']` gate when shown before email/password inputs appear.
  - Detect `"Verify your account before you sign in"` immediately after Sign In (do not overwrite with Create Account).
  - Support draft reentry via `[data-automation-id='continueButton']` alongside `adventureButton`.
  - Step 1 (`My Information`): fill `button#name--legalName--title` (`Prefix`) and `input#emailAddress--emailAddress`.
  - Step 2 (`My Experience` / `applyFlowMyExpPage`): fill Education fields (`formField-school`, `button[id$='--degree']`, `formField-fieldOfStudy`, `firstYearAttended`, `lastYearAttended`).
  - `_has_captcha()` must only match visible CAPTCHA/Turnstile iframes — never `[data-automation-id*='captcha']`, which falsely matches Workday's `noCaptchaWrapper`.

## CAPTCHA & Status Integrity Rules
- **Never** click through, solve, or bypass CAPTCHAs/anti-bot challenges (e.g. `jobs.lever.co` visible `hCaptcha` challenge on submit). Detect cleanly, leave status as `external_ats_review`, and record the direct ATS URL + reason in `notes`.
- Always inspect live DOM before changing form selectors.
- Mark `status='applied'` **only** after official confirmation (e.g. Workday `/completed/application` or `"Vous avez postulé à cet emploi"`, WTTJ `POST=201` / `"Envoyée"`), and `status='closed'` **only** on confirmed 404/expired postings.

## Git & Database Synchronization
- GitHub Actions (`sunday_apply.yml`) also pushes scan updates directly to `origin/main`.
- **Always** sync via `/Users/xvimnt/.local/share/mcp-servers/wttj-mcp/.venv/bin/python sync_db_and_push.py` (used by Paso 3 of `run_weekly_automation.sh`) instead of raw `git push` or force-pushing:
  - Merges remote `origin/main:applications.db` rows using strict status precedence (`applied` > `closed` > `external_ats_review` > `cover_letter_ready` > `discovered`) so local confirmed applications are never lost while remote discoveries are preserved.
