import sqlite3

DB_PATH = "/Users/xvimnt/.local/share/job-hunter-agent/applications.db"

def sync_ats_catalog():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    ats_engines = [
        ('careers.thalesgroup.com', 'Phenom Workday', '/Users/xvimnt/.local/share/job-hunter-agent/batch_thales_robust.py', '["wttj", "linkedin"]', 5, '3-step Phenom People / Workday with dynamic question filler & cookie bypass'),
        ('careers.chapsvision.com', 'Teamtailor', '/Users/xvimnt/.local/share/job-hunter-agent/ats_handlers/teamtailor.py', '["wttj", "direct"]', 1, 'Direct Teamtailor applicant multipart upload & questionnaire'),
        ('careers.silae.com', 'Teamtailor', '/Users/xvimnt/.local/share/job-hunter-agent/ats_handlers/teamtailor.py', '["wttj", "direct"]', 1, 'Teamtailor automated submission'),
        ('jobs.smartrecruiters.com', 'SmartRecruiters', '/Users/xvimnt/.local/share/job-hunter-agent/ats_handlers/smartrecruiters.py', '["wttj", "linkedin"]', 0, 'OneClick UI SmartRecruiters (DataDome protected, fallback to curated direct link)'),
        ('safran-group.com', 'Safran Careers', '/Users/xvimnt/.local/share/job-hunter-agent/ats_handlers/safran.py', '["wttj", "direct"]', 0, 'Safran internal careers portal (Cloudflare protected, fallback to curated direct link)'),
        ('jobs.siemens.com', 'Siemens Careers Marketplace', '/Users/xvimnt/.local/share/job-hunter-agent/ats_handlers/siemens.py', '["wttj", "direct"]', 0, 'Siemens Careers Marketplace multi-stage modal')
    ]
    
    for domain, name, script_path, platforms, success_count, notes in ats_engines:
        c.execute("""
            INSERT INTO ats_automations (domain, name, handler_script, supported_platforms, success_count, last_success, notes)
            VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?)
            ON CONFLICT(domain) DO UPDATE SET
                name = excluded.name,
                handler_script = excluded.handler_script,
                supported_platforms = excluded.supported_platforms,
                notes = excluded.notes,
                updated_at = CURRENT_TIMESTAMP;
        """, (domain, name, script_path, platforms, success_count, notes))
    
    conn.commit()
    print("✅ ATS automations catalog synchronized.")

sync_ats_catalog()
