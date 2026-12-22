from fastapi import FastAPI
from datetime import datetime, timezone

from app.database.database import create_tables
from app.api.website_routes import router as website_router
from app.api.access_log_routes import router as access_log_router
from app.api.chat_routes import router as chat_router
from app.api.conversation_routes import router as conversation_router
from app.api.product_routes import router as product_router
from app.api.demo_golf_routes import router as demo_golf_router
from app.api.booking_routes import router as booking_router
from app.api.tour_routes import router as tour_router
from app.api.ingestion_event_routes import router as ingestion_event_router
from app.api.integration_routes import router as integration_router

import app.models
from app.models.website_access_log import WebsiteAccessLog
from app.models.product import Product
from app.models.ingestion_job import IngestionJob
from app.models.website import Website
from app.database.database import SessionLocal


app = FastAPI(
    title="AI Web Knowledge Assistant + Demo Booking Platform",
    description="AI-powered web knowledge assistant with a separate demo venue booking platform",
    version="1.1.0"
)


@app.on_event("startup")
def startup_event():
    # Importing models above registers their tables with SQLAlchemy.
    create_tables()

    # Background tasks are process-local. If the API stopped while a job was
    # running, mark it interrupted so the user can safely retry it.
    db = SessionLocal()
    try:
        interrupted_jobs = db.query(IngestionJob).filter(
            IngestionJob.status.in_(["pending", "running"])
        ).all()
        for job in interrupted_jobs:
            job.status = "failed"
            job.error_message = (
                "Ingestion was interrupted because the backend stopped. "
                "Use Re-ingest Website to retry."
            )
            job.completed_at = datetime.now(timezone.utc)
            website = db.query(Website).filter(
                Website.id == job.website_id
            ).first()
            if website:
                website.status = "failed"
        if interrupted_jobs:
            db.commit()
    finally:
        db.close()


app.include_router(website_router)
app.include_router(access_log_router)
app.include_router(chat_router)
app.include_router(conversation_router)
app.include_router(product_router)
app.include_router(demo_golf_router)
app.include_router(booking_router)
app.include_router(tour_router)
app.include_router(ingestion_event_router)
app.include_router(integration_router)


@app.get("/")
def home():
    return {
        "message": "Welcome to AI Web Knowledge Assistant",
        "status": "Application is running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }
