"""
Cyber Cemetery - FastAPI Entry Point
赛博墓地 - 数字世界的安息之地
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import uvicorn
import os

from models import create_engine_and_tables

# Create engine at module level for get_db dependency
DB_URL = os.getenv("DATABASE_URL", "sqlite:///./cyber_cemetery.db")
engine = create_engine_and_tables(DB_URL)

app = FastAPI(
    title="Cyber Cemetery",
    description="赛博墓地 - 埋葬不想回忆和必须铭记的一切",
    version="0.1.0",
)

# CORS - allow frontend dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files for uploads
uploads_dir = os.path.join(os.path.dirname(__file__), "uploads")
os.makedirs(uploads_dir, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=uploads_dir), name="uploads")

# Routes
from routes.auth import router as auth_router
from routes.graves import router as graves_router
from routes.cemetery import router as cemetery_router

app.include_router(auth_router)
app.include_router(graves_router)
app.include_router(cemetery_router)


@app.get("/")
def root():
    return {
        "name": "赛博墓地 / Cyber Cemetery",
        "version": "0.1.0",
        "description": "埋葬不想回忆和必须铭记的一切",
        "docs": "/docs",
    }


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
