"""PostgreSQL feedback revisions and decisions, serialized by message."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import Engine, text

from app.db.sessions import ChatError
from app.schemas import Feedback, Intent

_LATEST = """
    SELECT f.feedback_id, f.rating, f.correction, f.consent_to_review, f.consent_to_train,
           m.request->>'text' AS utterance, m.response->>'intent' AS predicted,
           r.review_id, r.decision, r.corrected_intent, r.reason
    FROM chat_messages m
    JOIN LATERAL (
        SELECT * FROM chat_feedback
        WHERE message_id = m.message_id ORDER BY revision DESC LIMIT 1
    ) f ON true
    LEFT JOIN LATERAL (
        SELECT * FROM feedback_reviews
        WHERE feedback_id = f.feedback_id ORDER BY review_no DESC LIMIT 1
    ) r ON true
    WHERE f.consent_to_review
"""


@dataclass(frozen=True)
class FeedbackStore:
    engine: Engine

    def record(self, owner: UUID, body: Feedback) -> None:
        params = {**body.model_dump(), "correction": body.correction, "owner": owner}
        with self.engine.begin() as conn:
            message = conn.scalar(
                text("""
                SELECT m.message_id FROM chat_messages m
                JOIN chat_sessions s ON s.session_id = m.session_id
                WHERE m.message_id = :message_id AND s.owner_id = :owner
                FOR UPDATE OF m
            """),
                params,
            )
            if message is None:
                # Do not reveal whether another patient's message exists.
                raise ChatError(404, "MESSAGE_NOT_FOUND")
            latest = (
                conn.execute(
                    text("""
                SELECT revision, rating, correction, consent_to_review, consent_to_train
                FROM chat_feedback WHERE message_id = :message_id
                ORDER BY revision DESC LIMIT 1
            """),
                    params,
                )
                .mappings()
                .one_or_none()
            )
            if latest and all(
                latest[k] == params[k] for k in latest if k != "revision"
            ):
                return
            params["revision"] = latest["revision"] + 1 if latest else 1
            conn.execute(
                text("""
                INSERT INTO chat_feedback
                    (message_id, revision, rating, correction, consent_to_review, consent_to_train)
                VALUES (:message_id, :revision, :rating, :correction, :consent_to_review, :consent_to_train)
            """),
                params,
            )

    def current(self, *, for_training: bool = False):
        statement = _LATEST
        if for_training:
            statement += " AND f.consent_to_train AND r.decision = 'APPROVED'"
        with self.engine.connect() as conn:
            return (
                conn.execute(text(statement + " ORDER BY f.feedback_id"))
                .mappings()
                .all()
            )

    def review(
        self,
        feedback_id: UUID,
        reviewer: UUID,
        *,
        approve: bool,
        reason: str,
        corrected: Intent | None = None,
    ) -> UUID:
        if not reason.strip():
            raise ValueError("A review reason is required")
        with self.engine.begin() as conn:
            message = conn.scalar(
                text("""
                SELECT m.message_id FROM chat_messages m
                JOIN chat_feedback f ON f.message_id = m.message_id
                WHERE f.feedback_id = :fid FOR UPDATE OF m
            """),
                {"fid": feedback_id},
            )
            # Re-read after taking the same lock used by record().
            current = conn.scalar(
                text("""
                SELECT feedback_id FROM chat_feedback
                WHERE message_id = :mid ORDER BY revision DESC LIMIT 1
            """),
                {"mid": message},
            )
            if current != feedback_id:
                raise ValueError("Feedback is missing or superseded")
            result = conn.scalar(
                text("""
                INSERT INTO feedback_reviews
                    (feedback_id, review_no, reviewer_id, decision, reason, corrected_intent)
                SELECT f.feedback_id, (SELECT coalesce(max(review_no), 0) + 1
                    FROM feedback_reviews WHERE feedback_id = f.feedback_id),
                    :reviewer, :decision, :reason, :corrected
                FROM chat_feedback f WHERE f.feedback_id = :fid AND f.consent_to_review
                RETURNING review_id
            """),
                {
                    "fid": feedback_id,
                    "reviewer": reviewer,
                    "reason": reason.strip(),
                    "decision": "APPROVED" if approve else "REJECTED",
                    "corrected": corrected.value if corrected else None,
                },
            )
            if result is None:
                raise ValueError("Review consent missing")
            return result
