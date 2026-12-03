from app.db.base import Base
from app.models.application import ApplicationActivityLog, JobApplication
from app.models.cover_letter import CoverLetter, CoverLetterVersion
from app.models.customized_resume import CustomizedResume, CustomizedResumeVersion
from app.models.job import Job, JobScanLog, JobSourceLink
from app.models.job_match import JobMatchAnalysis, JobMatchingPreference
from app.models.job_source import JobSource
from app.models.notification import NotificationLog, NotificationPreference
from app.models.resume import MasterResume, MasterResumeVersion
from app.models.user import User

__all__ = [
    "Base",
    "User",
    "MasterResume",
    "MasterResumeVersion",
    "JobSource",
    "Job",
    "JobSourceLink",
    "JobScanLog",
    "JobMatchingPreference",
    "JobMatchAnalysis",
    "CustomizedResume",
    "CustomizedResumeVersion",
    "CoverLetter",
    "CoverLetterVersion",
    "JobApplication",
    "ApplicationActivityLog",
    "NotificationPreference",
    "NotificationLog",
]
