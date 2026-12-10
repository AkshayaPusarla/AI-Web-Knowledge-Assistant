import json

from app.models.ingestion_event import IngestionEvent


def record_ingestion_event(db, job_id, website_id, event_type, message, details=None):
    """Persist a small, user-safe progress event for polling/SSE clients."""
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


def make_progress_callback(db, job_id, website_id):
    def callback(event_type, message, details=None):
        record_ingestion_event(
            db, job_id, website_id, event_type, message, details
        )
    return callback
