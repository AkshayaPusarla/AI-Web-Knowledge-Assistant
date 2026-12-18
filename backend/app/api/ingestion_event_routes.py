import json

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.models.ingestion_event import IngestionEvent
from app.models.ingestion_job import IngestionJob


router = APIRouter(prefix="/websites", tags=["Ingestion Events"])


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
