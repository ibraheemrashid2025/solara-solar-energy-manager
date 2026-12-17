"""Run with: python -m uvicorn api.main:app --host 127.0.0.1 --port 8000."""

from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse

from .service import ArtifactError, EnergyService


app = FastAPI(title="Solar Energy Manager API", version="1.0.0")
service = EnergyService()


@app.exception_handler(ArtifactError)
def artifact_error(_request: Request, exc: ArtifactError):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.get("/health")
def health():
    catalog = service.catalog()
    return {"status": "ok", "models_available": sum(m["available"] for m in catalog["models"]),
            "training_days": catalog["training_days"], "test_days": catalog["test_days"]}


@app.get("/catalog")
def catalog():
    return service.catalog()


@app.get("/day")
def day(date: str = Query(pattern=r"^\d{4}-\d{2}-\d{2}$"),
        penalty: int = 50, seed: int = 0):
    try:
        return service.compare(date, penalty, seed)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/results/{name}")
def results(name: Literal["default", "experiments", "seeds"]):
    return service.result_table(name)


@app.get("/plots/{name}")
def plot(name: Literal["learning-curves", "experiment"]):
    return FileResponse(service.plot_path(name), media_type="image/png")
