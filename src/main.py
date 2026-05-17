from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(
    title="AgriShield FastAPI Backend",
    description="Backend service for the AgriShield multi-agent AI orchestrator",
    version="1.0.0"
)

@app.get("/")
def read_root():
    return {"status": "ok", "message": "AgriShield server is running on port 8000."}
