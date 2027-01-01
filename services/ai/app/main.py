import logging
from collections.abc import Callable
from contextlib import AsyncExitStack, asynccontextmanager

import httpx
from fastapi import FastAPI
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from .api import admin, chat, feedback, system
from .bootstrap import connect
from .ml.registry import Dependencies, Registry
from .ml.release import from_environment
from .settings import Settings


def create_app(
    settings: Settings | None = None,
    *,
    chat_service: chat.ChatService | None = None,
    readiness: Callable[[], bool] | None = None,
    verify_actor: admin.VerifyActor | None = None,
    registry: Registry | None = None,
) -> FastAPI:
    settings = settings or Settings()
    configured = bool(settings.rules_version and settings.faq_version)

    async def injected_ready():
        if configured and app.state.intent_model is None:
            return False
        return readiness is not None and await run_in_threadpool(readiness) is True

    @asynccontextmanager
    async def lifespan(service: FastAPI):
        state = service.state
        previous_feedback = state.feedback
        async with AsyncExitStack() as stack:
            if configured:
                try:
                    if registry is None:
                        owned = from_environment()
                        stack.push_async_callback(
                            run_in_threadpool, owned.engine.dispose
                        )
                        state.registry = owned
                    deps = Dependencies(
                        settings.rules_version,
                        settings.faq_version,
                        settings.encoder_version or None,
                    )
                    if settings.intent_version:
                        model = await run_in_threadpool(
                            state.registry.load, deps, settings.intent_version
                        )
                    else:
                        model = await run_in_threadpool(state.registry.load, deps)
                    if (
                        chat_service is None
                        and readiness is None
                        and verify_actor is None
                    ):
                        runtime = await connect(stack, settings, state.registry, model)
                        state.chat = runtime.chat
                        state.verify_actor = runtime.identity.verify_actor
                        state.feedback = runtime.feedback
                        state.readiness = runtime.ready
                    state.intent_model = model
                except (
                    OSError,
                    ValueError,
                    LookupError,
                    ImportError,
                    RuntimeError,
                    SQLAlchemyError,
                    httpx.InvalidURL,
                ) as exc:
                    logging.getLogger(__name__).warning(
                        "AI runtime unavailable (%s)", type(exc).__name__
                    )
                    await stack.aclose()
                    state.registry = registry
            try:
                yield
            finally:
                state.intent_model = None
                state.registry = registry
                state.chat = chat_service
                state.verify_actor = verify_actor
                state.feedback = previous_feedback
                state.readiness = injected_ready

    app = FastAPI(
        lifespan=lifespan,
        title="HQH Care AI",
        version="1.2.0",
        openapi_url="/openapi.json" if settings.docs_enabled else None,
    )
    app.state.intent_model = None
    app.state.readiness = injected_ready
    app.state.verify_actor = verify_actor
    app.state.registry = registry
    app.include_router(system.router)
    app.include_router(admin.router)
    chat.install(app, chat_service)
    feedback.install(app, None)
    return app


app = create_app()
