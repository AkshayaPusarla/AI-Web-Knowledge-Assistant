import json
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.database import SessionLocal, get_db
from app.models.ingestion_event import IngestionEvent
from app.models.ingestion_job import IngestionJob
from app.models.website import Website
from app.services.ingestion import ingest_website
from app.services.ingestion_events import make_progress_callback, record_ingestion_event


router = APIRouter(prefix="/websites", tags=["Ingestion Jobs"])


def _run_ingestion_job(job_id, website_id):
    db = SessionLocal()
    job = None
    try:
        job = db.query(IngestionJob).filter(IngestionJob.id == job_id).first()
        if not job:
            return
        job.status = "running"
        job.started_at = datetime.now(timezone.utc)
        db.commit()
        callback = make_progress_callback(db, job_id, website_id)
        callback("started", "Website ingestion started.", {"website_id": website_id})
        ingest_website(website_id, db, progress_callback=callback)
        job = db.query(IngestionJob).filter(IngestionJob.id == job_id).first()
        job.status = "completed"
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        callback("completed", "Website ingestion completed successfully.")
    except Exception as error:
        db.rollback()
        job = db.query(IngestionJob).filter(IngestionJob.id == job_id).first()
        if job:
            job.status = "failed"
            job.error_message = str(error)[:4000]
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
            record_ingestion_event(
                db, job_id, website_id, "failed",
                "Website ingestion could not be completed.",
                {"reason": str(error)[:1000]},
            )
    finally:
        db.close()


@router.post("/{website_id}/ingest/start", status_code=202)
def start_ingestion_job(
    website_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    website = db.query(Website).filter(Website.id == website_id).first()
    if not website:
        raise HTTPException(status_code=404, detail="Website not found.")

    active = db.query(IngestionJob).filter(
        IngestionJob.website_id == website_id,
        IngestionJob.status.in_(["pending", "running"]),
    ).first()
    if active:
        raise HTTPException(
            status_code=409,
            detail={"message": "An ingestion job is already running.", "job_id": active.id},
        )

    job = IngestionJob(website_id=website_id, status="pending")
    db.add(job)
    website.status = "pending"
    db.commit()
    db.refresh(job)
    background_tasks.add_task(_run_ingestion_job, job.id, website_id)
    return {"job_id": job.id, "website_id": website_id, "status": job.status}


@router.get("/jobs/{job_id}")
def get_ingestion_job(job_id: int, db: Session = Depends(get_db)):
    job = db.query(IngestionJob).filter(IngestionJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Ingestion job not found.")
    return {
        "job_id": job.id,
        "website_id": job.website_id,
        "status": job.status,
        "error_message": job.error_message,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        "created_at": job.created_at.isoformat() if job.created_at else None,
    }


@router.get("/jobs/{job_id}/events")
def get_ingestion_events(
    job_id: int,
    after_id: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    job = db.query(IngestionJob).filter(IngestionJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Ingestion job not found.")

    events = db.query(IngestionEvent).filter(
        IngestionEvent.job_id == job_id,
        IngestionEvent.id > after_id,
    ).order_by(IngestionEvent.id.asc()).limit(limit).all()

    return {
        "job_id": job_id,
        "status": job.status,
        "events": [
            {
                "id": event.id,
                "event_type": event.event_type,
                "message": event.message,
                "details": json.loads(event.details_json or "{}"),
                "created_at": event.created_at.isoformat() if event.created_at else None,
            }
            for event in events
        ],
        "next_after_id": events[-1].id if events else after_id,
    }
