import logging
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.routers import (
    ai,
    analytics,
    applications,
    auth,
    calendar,
    companies,
    dashboard,
    export,
    gmail,
    interviews,
    pages,
    resumes,
    settings as settings_router,
)

settings = get_settings()
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("careertrack")

app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
)

app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"success": False, "message": "An internal server error occurred."},
    )


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "ok", "app": settings.APP_NAME}


app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(applications.router)
app.include_router(companies.router)
app.include_router(resumes.router)
app.include_router(interviews.router)
app.include_router(calendar.router)
app.include_router(gmail.router)
app.include_router(ai.router)
app.include_router(analytics.router)
app.include_router(export.router)
app.include_router(settings_router.router)
app.include_router(pages.router)
