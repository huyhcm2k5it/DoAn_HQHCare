"""Compose the deployed AI service from a single, verified release."""

import asyncio
import logging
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
from app.ml.registry import Registry, read_json, version_id
from app.nlu.departments import canonical
from app.nlu.features import minilm_features
from app.nlu.intent import IntentModel
from app.nlu.specialty import Specialty
from app.retrieval.adapter import FAQAdapter
from app.retrieval.decision import FAQSearch, Thresholds
from app.retrieval.faq import BM25Index
from app.retrieval.hybrid import HybridIndex
from app.retrieval.minilm import EncoderSpec, MiniLMIndex
from app.retrieval.preview import PreviewFAQ
from app.retrieval.source import FAQSource
from app.settings import Settings


def load_specialty(registry: Registry, settings: Settings) -> Specialty:
    """SVM 2 is optional. Catalog lookups must work even without this bundle."""
    if not settings.specialty_version:
        return Specialty()
    try:
        from app.ml.encoder import encode
        from training.train_specialty import validate_model

        folder = registry.root / "specialty" / version_id(settings.specialty_version)
        revision = EncoderSpec.local().revision
        if settings.encoder_version != revision:
            raise ValueError("MiniLM revision mismatch")
        model = read_json(folder / "specialty-model.json")
        if model.get("schema_version") == "svm2-v3":
            from app.nlu.specialty_model import SpecialtyModel
            from app.nlu.specialty_policy import PolicyLoader

            package = read_json(folder / "manifest.json")
            from training.prepare import digest

            if (
                package.get("schema_version")
                not in {"specialty-release-v3", "specialty-release-v4"}
                or package.get("model_sha256")
                != digest(folder / "specialty-model.json")
                or package.get("release") != settings.specialty_version
            ):
                raise ValueError("Specialty package manifest mismatch")
            if (
                "preprocessing_version" not in model
                and digest(folder / "specialty-model.json")
                != "8aa8a00a92ef364c021f5ec13d048a254c404f5ec5ad0cba912621451e2667d1"
            ):
                raise ValueError(
                    "Unversioned specialty preprocessing; repackage with verified provenance"
                )
            checked = SpecialtyModel.model_validate(model)
            if (
                checked.preprocessing_version != "svm2-legacy-v3"
                and package.get("schema_version") != "specialty-release-v4"
            ):
                raise ValueError("Current preprocessing requires sealed release")
            if package.get("schema_version") == "specialty-release-v4":
                from app.ml.specialty_package import verify_folder

                verify_folder(folder, revision)
            if checked.encoder != revision:
                raise ValueError("Specialty encoder mismatch")
            encode(["kiểm tra mô hình"])
            return Specialty(
                classifier=lambda text: checked.predict([text], minilm_features)[0],
                expanded=True,
                symptoms_enabled=settings.specialty_symptoms_enabled,
                policy_loader=PolicyLoader(
                    folder / "navigation-policy.json",
                    package.get("policy_sha256", ""),
                    settings.facility_code,
                    allow_research=settings.specialty_research_enabled,
                ),
                release=settings.specialty_version,
            )
        validate_model(model, revision)
        # The approved list is deliberately separate from training examples.
        phrases = read_json(folder / "approved-phrases.json")
        if (
            not isinstance(phrases, list)
            or not phrases
            or any(
                not isinstance(p, str) or len(p) > 200 or not canonical(p)
                for p in phrases
            )
        ):
            raise ValueError("Expected approved service phrases")
        encode(["kiểm tra mô hình"])
        return Specialty.from_model(model, encode, revision, phrases)
    except (
        OSError,
        ValueError,
        TypeError,
        LookupError,
        ImportError,
        RuntimeError,
        OverflowError,
    ) as exc:
        logging.getLogger(__name__).warning(
            "Specialty suggestions disabled (%s)", type(exc).__name__
        )
        return Specialty()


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
    faq: FAQAdapter | PreviewFAQ
    version: str
    faq_version: str
    pinned: bool = False

    def database_ready(self) -> bool:
        # Detect incomplete migrations and a release change after startup.
        with self.source.engine.connect() as conn:
            version = conn.scalar(
                text(
                    "SELECT version FROM model_versions WHERE version=:v"
                    if self.pinned
                    else "SELECT version FROM model_versions WHERE active"
                ),
                {"v": self.version},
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
        if isinstance(self.faq, PreviewFAQ):
            return self.faq.ready()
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
    if settings.faq_preview:
        if settings.encoder_version != EncoderSpec.local().revision:
            raise ValueError("MiniLM revision mismatch")
        faq = await run_in_threadpool(
            PreviewFAQ, registry.root / "faq" / version_id(settings.faq_version)
        )
    else:
        search = await run_in_threadpool(load_faq, registry, settings, model)
        faq = FAQAdapter(search, settings.facility_code, FAQSource(registry.engine))
    specialty = await run_in_threadpool(load_specialty, registry, settings)
    source = FAQSource(registry.engine)
    # The patient token belongs only to Identity. Never share its HTTP client.
    identity_http = await stack.enter_async_context(http_client(settings.identity_url))
    catalog = await stack.enter_async_context(http_client(settings.catalog_url))
    appointment = await stack.enter_async_context(http_client(settings.appointment_url))
    identity = Identity(identity_http)
    process = dialogue(
        model,
        model.version,
        catalog,
        appointment,
        settings.facility_name,
        faq=faq,
        specialty=specialty,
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
        bool(settings.intent_version),
    )
