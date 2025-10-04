from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .db import init_db
from .routes.receipts import router as receipts_router

app = FastAPI(title="Sevita-AI API", version="0.1.0")

# CORS for local dev (adjust in prod)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def startup_event():
    init_db()

app.include_router(receipts_router, prefix="/api")

@app.get("/healthz")
def healthz():
    return {"status": "ok"}
