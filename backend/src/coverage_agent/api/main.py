"""FastAPI application entry point.

Read-only endpoints over a Store (Phase 5B's dashboard API): list cases,
fetch one case by appt_id. This layer never duplicates agent.py's logic —
it only reads whatever CaseRecord a case run already persisted.

Store selection mirrors ARCHITECTURE.md's documented config contract
(TABLE_NAME unset -> LocalJSONStore): DynamoDBStore only if a real table
name is configured, so running/previewing this API never requires AWS
credentials by default.

`# noqa: B008` on Depends(...) defaults below: this is FastAPI's own
documented dependency-injection pattern, not the mutable-default-argument
bug bugbear's B008 otherwise correctly catches.
"""

from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from coverage_agent.config import Settings, get_settings
from coverage_agent.models import CaseRecord
from coverage_agent.store import DynamoDBStore, LocalJSONStore, Store

app = FastAPI(title="Coverage Agent API", version="0.0.0")

# Local dev only: the Next.js dashboard runs on localhost:3000 by default.
# Read-only API — GET only, no mutating methods are exposed at all.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


def get_store(settings: Settings = Depends(get_settings)) -> Store:  # noqa: B008
    if settings.table_name:
        return DynamoDBStore(
            table_name=settings.table_name,
            region=settings.aws_region,
            profile_name=settings.aws_profile,
        )
    return LocalJSONStore(settings.demo_data_path)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/cases", response_model=list[CaseRecord])
def list_cases(store: Store = Depends(get_store)) -> list[CaseRecord]:  # noqa: B008
    records = store.list_all()
    return sorted(
        records,
        key=lambda r: r.updated_at.isoformat() if r.updated_at else "",
        reverse=True,
    )


@app.get("/cases/{appt_id}", response_model=CaseRecord)
def get_case(appt_id: str, store: Store = Depends(get_store)) -> CaseRecord:  # noqa: B008
    record = store.get(appt_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"No case found for appt_id={appt_id!r}")
    return record
