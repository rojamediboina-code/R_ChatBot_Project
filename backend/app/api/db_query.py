from fastapi import APIRouter, Depends

from app.models.user import User
from app.schemas.db_query import DatabaseQueryRequest, DatabaseQueryResponse, DatabaseQueryResult
from app.services.auth_service import get_current_user
from app.services.db_query_service import execute_sql, generate_sql_from_question, validate_sql


router = APIRouter(prefix="/api/db", tags=["database-query"])


@router.post("/query", response_model=DatabaseQueryResponse)
async def query_database(
    request: DatabaseQueryRequest,
    current_user: User = Depends(get_current_user),
) -> DatabaseQueryResponse:
    del current_user

    sql, explanation = await generate_sql_from_question(request.question, request.model)

    if not sql:
        return DatabaseQueryResponse(sql="", explanation=explanation, error=explanation)

    validate_sql(sql)
    columns, rows, execution_time_ms = await execute_sql(sql)

    return DatabaseQueryResponse(
        sql=sql,
        explanation=explanation,
        results=DatabaseQueryResult(
            columns=columns,
            rows=rows,
            row_count=len(rows),
            execution_time_ms=execution_time_ms,
        ),
    )
