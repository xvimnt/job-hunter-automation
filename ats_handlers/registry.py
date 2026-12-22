"""
Dynamic ATS Handler Registry and Orchestrator.
Discovers and executes domain-specific ATS handlers, updating SQLite registry.
"""

import sqlite3
from typing import Dict, Any, Optional
from urllib.parse import urlparse
from pathlib import Path
from ats_handlers.phenom_workday import PhenomWorkdayHandler
from ats_handlers.teamtailor import TeamtailorHandler
from ats_handlers.smartrecruiters import SmartRecruitersHandler
from ats_handlers.modern_ats import LeverHandler, AshbyHandler, GreenhouseHandler
from ats_handlers.handicap_job_auto import HandicapJobHandler
from ats_handlers.talents_handicap_auto import TalentsHandicapHandler
from ats_handlers.credit_agricole import CreditAgricoleHandler
from ats_handlers.gestmax import GestmaxHandler
from ats_handlers.cea_talentsoft import CEATalentSoftHandler
from ats_handlers.taleo import TaleoCareerSectionHandler
from ats_handlers.siemens import SiemensHandler
from ats_handlers.myworkdayjobs import MyWorkdayJobsHandler
from ats_handlers.successfactors import SuccessFactorsHandler
from ats_handlers.oraclecloud import OracleCloudHandler
from ats_handlers.talentsoft import TalentSoftHandler
from ats_handlers.icims import ICIMSHandler
from ats_handlers.talentplug import TalentPlugHandler
from ats_handlers.kula_easyapply import KulaEasyApplyHandler
from ats_handlers.nicoka import NicokaHandler
from ats_handlers.tzportal import TzPortalHandler
from ats_handlers.jobposting_pro import JobpostingProHandler
from ats_handlers.matador_wp import MatadorWPHandler
from ats_handlers.pauwelsconsulting import PauwelsConsultingHandler
from ats_handlers.hibob import HiBobHandler
from ats_handlers.helsing_gh import HelsingHandler
from ats_handlers.trakstar import TrakstarHandler
from ats_handlers.homerun import HomerunHandler

HANDLERS = [
    HelsingHandler,
    PhenomWorkdayHandler,
    TeamtailorHandler,
    SmartRecruitersHandler,
    LeverHandler,
    AshbyHandler,
    GreenhouseHandler,
    HandicapJobHandler,
    TalentsHandicapHandler,
    CreditAgricoleHandler,
    GestmaxHandler,
    CEATalentSoftHandler,
    TaleoCareerSectionHandler,
    SiemensHandler,
    MyWorkdayJobsHandler,
    SuccessFactorsHandler,
    OracleCloudHandler,
    TalentSoftHandler,
    ICIMSHandler,
    TalentPlugHandler,
    KulaEasyApplyHandler,
    NicokaHandler,
    TzPortalHandler,
    JobpostingProHandler,
    MatadorWPHandler,
    PauwelsConsultingHandler,
    HiBobHandler,
    TrakstarHandler,
    HomerunHandler,
]

class ATSRegistry:
    def __init__(self, db_path: Path, candidate: Dict[str, Any], cv_path: Path):
        self.db_path = db_path
        self.candidate = candidate
        self.cv_path = cv_path
        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS ats_automations (
                domain TEXT PRIMARY KEY,
                name TEXT,
                handler_script TEXT,
                supported_platforms TEXT,
                last_success TIMESTAMP,
                success_count INTEGER DEFAULT 0,
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()

    def get_handler(self, url: str) -> Optional[Any]:
        parsed = urlparse(url)
        domain = parsed.netloc.lower()

        for handler_cls in HANDLERS:
            instance = handler_cls(self.candidate, self.cv_path)
            for d in instance.domains:
                if d in domain:
                    return instance

        # Fallback check url patterns
        u_low = url.lower()
        if "myworkdayjobs.com" in u_low:
            return MyWorkdayJobsHandler(self.candidate, self.cv_path)
        if "jobseqno=" in u_low or "thalesgroup.com" in u_low:
            return PhenomWorkdayHandler(self.candidate, self.cv_path)
        if "teamtailor" in u_low:
            return TeamtailorHandler(self.candidate, self.cv_path)
        if "smartrecruiters" in u_low:
            return SmartRecruitersHandler(self.candidate, self.cv_path)
        if "/talentcommunity/apply/" in u_low or "sapsf" in u_low or "successfactors" in u_low:
            return SuccessFactorsHandler(self.candidate, self.cv_path)
        if "/sites/cx/" in u_low or "oraclecloud.com" in u_low:
            return OracleCloudHandler(self.candidate, self.cv_path)
        if "gh_jid=" in u_low or "greenhouse.io" in u_low or "grnh.se" in u_low:
            return GreenhouseHandler(self.candidate, self.cv_path)
        if "ashbyhq.com" in u_low or "ashby_jid=" in u_low:
            return AshbyHandler(self.candidate, self.cv_path)
        if "lever.co" in u_low:
            return LeverHandler(self.candidate, self.cv_path)
        if "ats.welcometothejungle.com" in u_low or "kula.ai" in u_low or "easyapply.jobs" in u_low:
            return KulaEasyApplyHandler(self.candidate, self.cv_path)
        if "nicoka.com" in u_low:
            return NicokaHandler(self.candidate, self.cv_path)
        if "tzportal.io" in u_low:
            return TzPortalHandler(self.candidate, self.cv_path)
        if "jobposting.pro" in u_low:
            return JobpostingProHandler(self.candidate, self.cv_path)
        if "kaino-consulting.com" in u_low:
            return MatadorWPHandler(self.candidate, self.cv_path)
        if "careers.thefork.com" in u_low and "jobid=" in u_low:
            return GreenhouseHandler(self.candidate, self.cv_path)
        if "joinus.canalplus.com" in u_low:
            return SuccessFactorsHandler(self.candidate, self.cv_path)
        if "pauwelsconsulting.com" in u_low:
            return PauwelsConsultingHandler(self.candidate, self.cv_path)
        if "careers.hibob.com" in u_low or "hibob.com" in u_low:
            return HiBobHandler(self.candidate, self.cv_path)
        if "helsing.ai" in u_low:
            return HelsingHandler(self.candidate, self.cv_path)
        if "hire.trakstar.com" in u_low:
            return TrakstarHandler(self.candidate, self.cv_path)
        if "homerun.co" in u_low:
            return HomerunHandler(self.candidate, self.cv_path)

        return None

    def record_domain(self, domain: str, handler_name: str, script_name: str, success: bool = False, notes: str = ""):
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO ats_automations (domain, name, handler_script, supported_platforms, notes, updated_at)
            VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(domain) DO UPDATE SET
                name = excluded.name,
                handler_script = excluded.handler_script,
                notes = excluded.notes,
                updated_at = CURRENT_TIMESTAMP
        """, (domain, handler_name, script_name, handler_name, notes))

        if success:
            cur.execute("""
                UPDATE ats_automations 
                SET success_count = success_count + 1, last_success = CURRENT_TIMESTAMP
                WHERE domain = ?
            """, (domain,))

        conn.commit()
