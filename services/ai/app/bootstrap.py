"""Compose the deployed AI service from a single, verified release."""

import asyncio
from contextlib import AsyncExitStack
from dataclasses import dataclass

import httpx
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from app.api.auth import Identity
from app.api.chat import ChatService
from app.db.feedback import FeedbackStore
from app.db.sessions import Sessions
from app.dialogue.runtime import dialogue
from app.ml.registry import Registry, version_id
from app.nlu.features import minilm_features
from app.nlu.intent import IntentModel
from app.retrieval.adapter import FAQAdapter
from app.retrieval.decision import FAQSearch, Thresholds
from app.retrieval.faq import BM25Index
from app.retrieval.hybrid import HybridIndex
from app.retrieval.minilm import EncoderSpec, MiniLMIndex
from app.retrieval.source import FAQSource
from app.settings import Settings


def load_faq(registry: Registry, settings: Settings, model: IntentModel) -> FAQSearch:
    version = version_id(settings.faq_version)
    folder = registry.root / "faq" / version
    profile = Thresholds.model_validate_json((folder / "thresholds.json").read_bytes())
    if profile.faq_version != version:
        raise ValueError("FAQ profile does not match active release")
    if model.name == "M3" or profile.method != "bm25":
        if settings.encoder_version != EncoderSpec.local().revision:
            raise ValueError("MiniLM revision mismatch")
        # Exercise the actual shared encoder before accepting requests.
        minilm_features(["kiểm tra mô hình"])
    if profile.method in ("bm25", "hybrid"):
        lexical = BM25Index.load(
            (folder / "bm25.json").read_bytes(), expected_version=version
        )
        if profile.method == "bm25":
            return FAQSearch(lexical, profile)
    semantic = MiniLMIndex.load(
        (folder / "minilm.json").read_bytes(), expected_version=version
    )
    if profile.method == "hybrid":
        if profile.rrf_k is None:
            raise ValueError("Hybrid needs a locked RRF k")
        return FAQSearch(HybridIndex(lexical, semantic, k=profile.rrf_k), profile)
    return FAQSearch(semantic, profile)


def http_client(origin: str) -> httpx.AsyncClient:
    url = httpx.URL(origin)
    if (
        url.scheme not in ("http", "https")
        or not url.host
        or url.userinfo
        or url.path != "/"
        or url.query
        or url.fragment
    ):
        raise ValueError("Expected an internal HTTP origin")
    return httpx.AsyncClient(
        base_url=url, timeout=1.5, trust_env=False, follow_redirects=False
    )


@dataclass(frozen=True)
class Runtime:
    identity: Identity
    chat: ChatService
    feedback: FeedbackStore
    clients: tuple[httpx.AsyncClient, ...]
    source: FAQSource
    faq: FAQAdapter
    version: str
    faq_version: str

    def database_ready(self) -> bool:
        # Detect incomplete migrations and a release change after startup.
        with self.source.engine.connect() as conn:
            version = conn.scalar(
                text("SELECT version FROM model_versions WHERE active")
            )
            if version != self.version:
                return False
            conn.execute(
                text("""
                SELECT s.owner_id, d.dialogue_context, m.message_id, c.suggestion_id, f.revision
                FROM chat_sessions s, chat_session_slots d, chat_messages m,
                     chat_suggestions c, chat_feedback f WHERE false
            """)
            )
        return self.source.ready(self.faq.search, self.faq.facility, self.faq_version)

    async def ready(self) -> bool:
        async def healthy(client):
            try:
                return (await client.get("/health/ready")).status_code == 200
            except httpx.HTTPError:
                return False

        try:
            async with asyncio.timeout(1.8):
                return all(
                    await asyncio.gather(
                        asyncio.to_thread(self.database_ready),
                        *(healthy(client) for client in self.clients),
                    )
                )
        except (OSError, SQLAlchemyError, ValueError):
            return False


async def connect(
    stack: AsyncExitStack, settings: Settings, registry: Registry, model: IntentModel
) -> Runtime:
    if (
        not model.version
        or not settings.facility_code.strip()
        or not settings.facility_name.strip()
    ):
        raise ValueError("Missing active model version or facility")
    search = await run_in_threadpool(load_faq, registry, settings, model)
    source = FAQSource(registry.engine)
    faq = FAQAdapter(search, settings.facility_code, source)
    # The patient token belongs only to Identity. Never share its HTTP client.
    identity_http = await stack.enter_async_context(http_client(settings.identity_url))
    catalog = await stack.enter_async_context(http_client(settings.catalog_url))
    appointment = await stack.enter_async_context(http_client(settings.appointment_url))
    identity = Identity(identity_http)
    process = dialogue(
        model, model.version, catalog, appointment, settings.facility_name, faq=faq
    )
    chat = ChatService(Sessions(registry.engine), identity.verify_patient, process)
    return Runtime(
        identity,
        chat,
        FeedbackStore(registry.engine),
        (identity_http, catalog, appointment),
        source,
        faq,
        model.version,
        settings.faq_version,
    )
