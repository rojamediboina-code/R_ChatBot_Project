import json
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import SessionLocal, get_db_session
from app.models.user import User
from app.schemas.research_digest import (
    ResearchDigestReport,
    ResearchSessionCreateRequest,
    ResearchSessionResponse,
    ResearchUpdateResponse,
)
from app.services.auth_service import get_current_user
from app.services.research_digest_service import (
    append_research_update,
    create_research_session,
    delete_research_session,
    get_research_session,
    list_research_sessions,
    list_research_updates,
    run_research_digest,
    update_research_session_progress,
)

router = APIRouter(prefix="/api/research", tags=["research-digest"])


def _serialize_session_response(session) -> ResearchSessionResponse:
    report = None
    if session.report_json:
        try:
            report = ResearchDigestReport.model_validate(json.loads(session.report_json))
        except Exception:
            report = None

    return ResearchSessionResponse(
        id=session.id,
        topic=session.topic,
        model=session.model,
        include_pdf_reading=session.include_pdf_reading,
        max_iterations=session.max_iterations,
        max_papers_per_iteration=session.max_papers_per_iteration,
        status=session.status,
        iterations_completed=session.iterations_completed,
        error_message=session.error_message,
        report=report,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


@router.post("/sessions", response_model=ResearchSessionResponse)
async def create_session(
    body: ResearchSessionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> ResearchSessionResponse:
    topic = body.topic.strip()
    if not topic:
        raise HTTPException(status_code=400, detail="Topic is required")

    session = await create_research_session(
        db,
        user_id=current_user.id,
        topic=topic,
        include_pdf_reading=body.include_pdf_reading,
        max_iterations=body.max_iterations,
        max_papers_per_iteration=body.max_papers_per_iteration,
        model=body.model,
    )
    return _serialize_session_response(session)


@router.get("/sessions", response_model=list[ResearchSessionResponse])
async def get_sessions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> list[ResearchSessionResponse]:
    sessions = await list_research_sessions(db, current_user.id)
    return [_serialize_session_response(s) for s in sessions]


@router.get("/sessions/{session_id}", response_model=ResearchSessionResponse)
async def get_session(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> ResearchSessionResponse:
    session = await get_research_session(db, session_id=session_id, user_id=current_user.id)
    if not session:
        raise HTTPException(status_code=404, detail="Research session not found")
    return _serialize_session_response(session)


@router.get("/sessions/{session_id}/updates", response_model=list[ResearchUpdateResponse])
async def get_session_updates(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> list[ResearchUpdateResponse]:
    session = await get_research_session(db, session_id=session_id, user_id=current_user.id)
    if not session:
        raise HTTPException(status_code=404, detail="Research session not found")

    updates = await list_research_updates(db, session_id)
    out: list[ResearchUpdateResponse] = []
    for item in updates:
        try:
            payload = json.loads(item.payload_json)
        except Exception:
            payload = {"type": "unknown", "message": "Failed to parse payload"}

        out.append(
            ResearchUpdateResponse(
                id=item.id,
                session_id=item.session_id,
                step_index=item.step_index,
                event_type=item.event_type,
                payload=payload,
                created_at=item.created_at,
            )
        )
    return out


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> Response:
    deleted = await delete_research_session(db, session_id=session_id, user_id=current_user.id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Research session not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/sessions/{session_id}/run", response_class=StreamingResponse)
async def run_session(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    async with SessionLocal() as preflight_db:
        preflight_session = await get_research_session(
            preflight_db,
            session_id=session_id,
            user_id=current_user.id,
        )
        if not preflight_session:
            raise HTTPException(status_code=404, detail="Research session not found")

        if preflight_session.status == "running":
            raise HTTPException(status_code=409, detail="Research session is already running")

        if preflight_session.status == "completed":
            raise HTTPException(
                status_code=409,
                detail="Research session is already completed. Create a new session to run again.",
            )

    run_topic = preflight_session.topic
    run_include_pdf = preflight_session.include_pdf_reading
    run_max_iterations = preflight_session.max_iterations
    run_max_papers_per_iteration = preflight_session.max_papers_per_iteration
    run_model = preflight_session.model

    async def generate():
        async with SessionLocal() as db:
            await update_research_session_progress(
                db,
                session_id=session_id,
                status="running",
                iterations_completed=0,
                error_message=None,
            )

            step_index = 0
            report_payload: dict[str, Any] | None = None

            try:
                async for event in run_research_digest(
                    topic=run_topic,
                    include_pdf_reading=run_include_pdf,
                    max_iterations=run_max_iterations,
                    max_papers_per_iteration=run_max_papers_per_iteration,
                    model=run_model,
                ):
                    step_index += 1
                    event_type = str(event.get("type", "status"))
                    await append_research_update(
                        db,
                        session_id=session_id,
                        step_index=step_index,
                        event_type=event_type,
                        payload=event,
                    )

                    if event_type == "iteration_complete":
                        await update_research_session_progress(
                            db,
                            session_id=session_id,
                            status="running",
                            iterations_completed=int(event.get("iteration", 0)),
                        )

                    if event_type == "report":
                        report_payload = event.get("report")

                    yield f"data: {json.dumps(event)}\n\n"

                if report_payload:
                    report = ResearchDigestReport.model_validate(report_payload)
                    await update_research_session_progress(
                        db,
                        session_id=session_id,
                        status="completed",
                        report=report,
                    )
                else:
                    await update_research_session_progress(
                        db,
                        session_id=session_id,
                        status="failed",
                        error_message="Run completed without a final report.",
                    )

            except Exception as exc:
                error_event = {
                    "type": "error",
                    "message": f"Research run failed: {exc}",
                }
                step_index += 1
                await append_research_update(
                    db,
                    session_id=session_id,
                    step_index=step_index,
                    event_type="error",
                    payload=error_event,
                )
                await update_research_session_progress(
                    db,
                    session_id=session_id,
                    status="failed",
                    error_message=str(exc),
                )
                yield f"data: {json.dumps(error_event)}\n\n"

        yield "data: [DONE]\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")
