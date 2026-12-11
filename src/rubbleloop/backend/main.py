from pathlib import Path

from fastapi import FastAPI

from rubbleloop.data_access.spatial import list_available_layers


PROJECT_ROOT = Path(__file__).resolve().parents[3]

app = FastAPI(
    title="RubbleLoop API",
    description="Spatial decision support API for debris management and reconstruction in Gaza.",
    version="0.1.0",
)


@app.get("/")
def root():
    return {
        "name": "RubbleLoop API",
        "version": "0.1.0",
        "documentation": "/docs",
    }


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.get("/layers")
def get_layers():
    return list_available_layers(PROJECT_ROOT)