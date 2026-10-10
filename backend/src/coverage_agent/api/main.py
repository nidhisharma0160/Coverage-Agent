"""FastAPI application entry point.

Read-only endpoints over a Store (Phase 5B's dashboard API): list cases,
fetch one case by appt_id. This layer never duplicates agent.py's logic —
it only reads whatever CaseRecord a case run already persisted.

Store selection mirrors ARCHITECTURE.md's documented config contract
(TABLE_NAME unset -> LocalJSONStore): DynamoDBStore only if a real table
name is configured, so running/previewing this API never requires AWS
credentials by default.

Phase 6 (public demo deployment, lambda_handler.py) runs this exact `app`
object unmodified behind Mangum — no separate "public" API exists, so
there is only ever one read-API code path to audit. Two settings-driven
behaviors matter only in that deployment: `cors_allowed_origin` (restricts
the browser origin allowed to call this API — defaults to local dev) and
`public_demo_mode`/`public_demo_appt_id_list` (an allowlist filter, off by
default so local dev/offline usage is completely unaffected; when on, an
empty allowlist fails closed to "serve nothing", never "serve everything").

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

# Read-only API — GET only, no mutating methods are exposed at all.
# allow_origins is a single configured origin (never "*"): local dev
# default is localhost:3000; the Lambda deployment sets CORS_ALLOWED_ORIGIN
# to the deployed Amplify Hosting URL.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().cors_allowed_origin],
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


def _allowed(appt_id: str, settings: Settings) -> bool:
    if not settings.public_demo_mode:
        return True
    # Fail closed: in public demo mode, a missing/empty allowlist serves
    # nothing, never "no restriction" — the inverse of the local-dev default.
    return appt_id in settings.public_demo_appt_id_list


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/cases", response_model=list[CaseRecord])
def list_cases(
    store: Store = Depends(get_store),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> list[CaseRecord]:
    records = [r for r in store.list_all() if _allowed(r.appt_id, settings)]
    return sorted(
        records,
        key=lambda r: r.updated_at.isoformat() if r.updated_at else "",
        reverse=True,
    )


@app.get("/cases/{appt_id}", response_model=CaseRecord)
def get_case(
    appt_id: str,
    store: Store = Depends(get_store),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> CaseRecord:
    record = store.get(appt_id) if _allowed(appt_id, settings) else None
    if record is None:
        raise HTTPException(status_code=404, detail=f"No case found for appt_id={appt_id!r}")
    return record
