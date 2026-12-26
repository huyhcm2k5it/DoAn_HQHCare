"""IA-010 adapter. The host owns a dedicated AsyncClient for Identity."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

import httpx
from pydantic import BaseModel, StrictBool, ValidationError

from app.api.admin import VerifiedActor
from app.db.sessions import ChatError
from app.schemas import Meta, Text, Timestamp


class Assignment(BaseModel):
    capability: Text
    scopeKey: Text
    enabled: StrictBool


class IdentitySession(BaseModel):
    userId: UUID
    actorType: Literal["PATIENT", "DOCTOR", "STAFF"]
    capabilities: list[Assignment]
    expiresAt: Timestamp


class SessionResponse(BaseModel):
    data: IdentitySession
    meta: Meta


@dataclass(frozen=True)
class Identity:
    http: httpx.AsyncClient

    async def _session(self, token: str) -> IdentitySession:
        if not token or not token.isascii() or not token.isprintable() or " " in token:
            raise ChatError(401, "UNAUTHORIZED")
        try:
            response = await self.http.get(
                "/api/v1/auth/session",
                headers={"Authorization": f"Bearer {token}"},
                follow_redirects=False,
            )
        except (httpx.HTTPError, OSError, TimeoutError):
            raise ConnectionError("Identity unavailable") from None
        if response.status_code == 401:
            raise ChatError(401, "UNAUTHORIZED")
        if response.status_code == 403:
            raise ChatError(403, "FORBIDDEN")
        if response.status_code != 200:
            raise ConnectionError("Unexpected Identity response")
        try:
            session = SessionResponse.model_validate_json(response.content).data
        except ValidationError:
            raise ConnectionError("Malformed Identity response") from None
        if session.expiresAt <= datetime.now(UTC):
            raise ChatError(401, "UNAUTHORIZED")
        return session

    async def verify_patient(self, token: str) -> UUID:
        session = await self._session(token)
        if session.actorType != "PATIENT":
            raise ChatError(403, "FORBIDDEN")
        return session.userId

    async def verify_actor(self, token: str) -> VerifiedActor | None:
        try:
            session = await self._session(token)
        except ChatError as exc:
            # admin.get_models distinguishes unauthenticated from denied actors.
            return None if exc.status == 401 else VerifiedActor("DENIED", frozenset())
        # This service's model list has no department scope.
        capabilities = frozenset(
            item.capability
            for item in session.capabilities
            if item.enabled and item.scopeKey == "GLOBAL"
        )
        return VerifiedActor(session.actorType, capabilities)
