from fastapi import FastAPI

from app.database.database import create_tables
from app.api.website_routes import router as website_router
from app.api.access_log_routes import router as access_log_router
from app.api.chat_routes import router as chat_router
from app.api.product_routes import router as product_router

import app.models
from app.models.website_access_log import WebsiteAccessLog
from app.models.product import Product


app = FastAPI(
    title="AI Web Knowledge Assistant",
    description="AI-powered Web Scraping and Knowledge Chatbot",
    version="1.0.0"
)


@app.on_event("startup")
def startup_event():
    # Importing WebsiteAccessLog above registers the model with SQLAlchemy.
    create_tables()


app.include_router(website_router)
app.include_router(access_log_router)
app.include_router(chat_router)
app.include_router(product_router)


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
