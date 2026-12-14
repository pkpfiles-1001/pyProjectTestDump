from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db, init_db
from app.deps import require_manager
from app.models import Document
from app.routers import approvals, chat, customers, documents, tickets
from app.schemas import HealthOut, ManagerVerifyOut


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.prepare_directories()
    init_db()
    yield


app = FastAPI(
    title="IntelliSupport AI API",
    description="Agentic customer support with RAG and human-in-the-loop approval.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(customers.router)
app.include_router(tickets.router)
app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(approvals.router)


@app.get("/health", response_model=HealthOut, tags=["System"])
def health(db: Session = Depends(get_db)) -> HealthOut:
    count = db.scalar(select(func.count(Document.id))) or 0
    return HealthOut(status="ok", llm_configured=settings.llm_configured, documents=count)


@app.get("/manager/verify", response_model=ManagerVerifyOut, tags=["System"])
def verify_manager(manager: str = Depends(require_manager)) -> ManagerVerifyOut:
    return ManagerVerifyOut(ok=True, manager=manager)


dist_dir = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if dist_dir.exists():
    app.mount("/", StaticFiles(directory=str(dist_dir), html=True), name="frontend")
else:

    @app.get("/", include_in_schema=False)
    def root() -> JSONResponse:
        return JSONResponse(
            {
                "name": "IntelliSupport AI",
                "docs": "/docs",
                "health": "/health",
                "message": "Backend is running. Start the frontend with `npm run dev`.",
            }
        )
