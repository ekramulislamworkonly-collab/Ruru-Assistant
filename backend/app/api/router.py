from fastapi import APIRouter

from app.api.v1.applications import router as applications_router
from app.api.v1.auth import router as auth_router
from app.api.v1.cover_letters import router as cover_letters_router
from app.api.v1.customized_resumes import router as customized_resumes_router
from app.api.v1.health import router as health_router
from app.api.v1.job_sources import router as job_sources_router
from app.api.v1.jobs import router as jobs_router
from app.api.v1.master_resume import router as master_resume_router
from app.api.v1.matching import router as matching_router
from app.api.v1.mock_portal import router as mock_portal_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.users import router as users_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(users_router)
api_router.include_router(master_resume_router)
api_router.include_router(customized_resumes_router)
api_router.include_router(cover_letters_router)
api_router.include_router(job_sources_router)
api_router.include_router(jobs_router)
api_router.include_router(matching_router)
api_router.include_router(applications_router)
api_router.include_router(mock_portal_router)
api_router.include_router(notifications_router)
