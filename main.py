"""
KYC Document Processing Pipeline
FastAPI application entry point
"""

import os
import uvicorn
from dotenv import load_dotenv

# Load environment variables
load_dotenv(override=True)
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse

from agents.orchestrator import router as orchestrator_router

app = FastAPI(
    title="KYC Document Processing Pipeline",
    description="MVP multi-agent pipeline for processing Indian identity documents",
    version="0.1.0"
)

# Mount static files
app.mount("/static", StaticFiles(directory="frontend/static"), name="static")

# Setup templates
templates = Jinja2Templates(directory="frontend/templates")

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(orchestrator_router, prefix="/api/v1/kyc")


@app.get("/", response_class=HTMLResponse)
async def frontend(request: Request):
    """Serve the frontend application"""
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/demo", response_class=HTMLResponse)
async def demo(request: Request):
    """Serve the demo page"""
    return templates.TemplateResponse("demo.html", {"request": request})

@app.get("/api")
async def api_root():
    """API health check endpoint"""
    return {"message": "KYC Document Processing Pipeline API is running"}


@app.get("/health")
async def health():
    """Health check endpoint"""
    return {"status": "healthy", "service": "kyc-pipeline"}


if __name__ == "__main__":
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    debug = os.getenv("DEBUG", "False").lower() == "true"
    log_level = os.getenv("LOG_LEVEL", "info").lower()
    
    uvicorn.run(
        "main:app",
        host=host,
        port=port,
        reload=debug,
        log_level=log_level
    )