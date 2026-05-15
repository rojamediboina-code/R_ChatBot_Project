from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from app.models.user import User
from app.schemas.dataframe_query import DataFrameQueryResponse
from app.services.auth_service import get_current_user
from app.services.dataframe_query_service import (
    answer_question_with_dataframe,
    load_dataframe_from_google_sheet,
    load_dataframe_from_upload,
)

router = APIRouter(prefix="/api/dataframe", tags=["dataframe-query"])


@router.post("/query", response_model=DataFrameQueryResponse)
async def query_dataframe(
    question: str = Form(...),
    model: str | None = Form(default=None),
    google_sheet_id: str | None = Form(default=None),
    google_sheet_url: str | None = Form(default=None),
    worksheet: str | None = Form(default=None),
    file: UploadFile | None = File(default=None),
    current_user: User = Depends(get_current_user),
) -> DataFrameQueryResponse:
    del current_user

    has_file = file is not None
    has_google_source = bool((google_sheet_id or "").strip() or (google_sheet_url or "").strip())

    if has_file == has_google_source:
        raise HTTPException(
            status_code=400,
            detail="Provide exactly one source: an uploaded file or Google Sheet id/url",
        )

    try:
        if has_file:
            assert file is not None
            file_bytes = await file.read()
            df, source_name = await run_in_threadpool(load_dataframe_from_upload, file.filename or "", file_bytes)
            source_type = "file"
        else:
            df, source_name = await run_in_threadpool(
                load_dataframe_from_google_sheet,
                google_sheet_id=google_sheet_id,
                google_sheet_url=google_sheet_url,
                worksheet=worksheet,
            )
            source_type = "google_sheet"

        answer = await run_in_threadpool(
            answer_question_with_dataframe,
            df=df,
            question=question,
            model=model,
        )

        return DataFrameQueryResponse(
            answer=answer,
            source_type=source_type,
            source_name=source_name,
            row_count=int(df.shape[0]),
            column_count=int(df.shape[1]),
            columns=[str(c) for c in df.columns.tolist()],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to query dataframe: {exc}") from exc
