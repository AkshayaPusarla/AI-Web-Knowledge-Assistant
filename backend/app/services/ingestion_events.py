import json

from app.database.database import SessionLocal
from app.models.ingestion_event import IngestionEvent


def record_ingestion_event(db, job_id, website_id, event_type, message, details=None):
    event = IngestionEvent(
        job_id=job_id,
        website_id=website_id,
        event_type=event_type,
        message=message,
        details_json=json.dumps(details or {}, ensure_ascii=False, default=str),
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def make_progress_callback(job_id, website_id):
    """Persist progress in a short independent transaction."""
    def callback(event_type, message, details=None):
        event_db = SessionLocal()
        try:
            record_ingestion_event(
                event_db, job_id, website_id, event_type, message, details
            )
        finally:
            event_db.close()
    return callback
