"""Patient feedback router. Reuse the chat service's verified patient."""

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.security import HTTPBearer
from starlette.concurrency import run_in_threadpool

from app.api.chat import ChatRoute, authorize
from app.db.feedback import FeedbackStore
from app.db.sessions import ChatError
from app.schemas import Error, Feedback, Receipt

router = APIRouter(
    route_class=ChatRoute,
    dependencies=[
        Depends(
            HTTPBearer(scheme_name="bearerAuth", bearerFormat="JWT", auto_error=False)
        )
    ],
    responses={i: {"model": Error} for i in (400, 401, 403, 404, 422, 429, 503)},
)


@router.post("/chat/feedback", status_code=201, operation_id="submitFeedback")
async def submit_feedback(body: Feedback, request: Request) -> Receipt:
    _, owner = await authorize(request)
    store = getattr(request.app.state, "feedback", None)
    if store is None:
        raise ChatError(503, "AI_NOT_READY")
    await run_in_threadpool(store.record, owner, body)
    return Receipt(
        status="PENDING_REVIEW" if body.consent_to_review else "RECORDED",
        meta=request.state.meta,
    )


def install(app: FastAPI, store: FeedbackStore | None) -> None:
    if not hasattr(app.state, "feedback"):
        app.include_router(router)
    app.state.feedback = store
