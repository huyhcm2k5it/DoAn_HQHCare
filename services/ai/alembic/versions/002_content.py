"""Versioned FAQ content, message feedback and review history."""

from alembic import op

revision = "002_content"
down_revision = "003_models"
branch_labels = None
depends_on = None


def upgrade():
    # Keep the shared operator classes outside the temporary test schema.
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA public")
    op.execute(r"""
    CREATE TABLE faq_entries (
        faq_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        faq_code text NOT NULL UNIQUE CHECK (faq_code ~ '\S'),
        group_code text NOT NULL CHECK (group_code ~ '\S'),
        created_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute(r"""
    CREATE TABLE faq_versions (
        version_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        faq_id uuid NOT NULL REFERENCES faq_entries(faq_id) ON DELETE RESTRICT,
        version_no integer NOT NULL CHECK (version_no > 0),
        facility_code text NOT NULL CHECK (facility_code ~ '\S'),
        question text NOT NULL CHECK (question ~ '\S'),
        answer text NOT NULL CHECK (answer ~ '\S'),
        source_ref text NOT NULL CHECK (source_ref ~ '^(project|simulated):\S'),
        draft_source text NOT NULL CHECK (draft_source ~ '\S'),
        status text NOT NULL DEFAULT 'DRAFT',
        approved_by uuid,
        approved_at timestamptz,
        valid_from timestamptz NOT NULL,
        valid_to timestamptz,
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (faq_id, version_no),
        CONSTRAINT ck_faq_period CHECK (
            valid_to IS NULL OR valid_from < valid_to
        ),
        CONSTRAINT ck_faq_approval CHECK (
            (status = 'DRAFT' AND approved_by IS NULL AND approved_at IS NULL)
            OR (status IN ('APPROVED', 'REVOKED')
                AND approved_by IS NOT NULL AND approved_at IS NOT NULL)
        ),
        CONSTRAINT ex_faq_approved_period EXCLUDE USING gist (
            faq_id WITH =,
            facility_code WITH =,
            tstzrange(valid_from, valid_to, '[)') WITH &&
        ) WHERE (status = 'APPROVED')
    )""")
    op.execute(r"""
    CREATE TABLE faq_variants (
        variant_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        version_id uuid NOT NULL REFERENCES faq_versions(version_id) ON DELETE RESTRICT,
        variant_text text NOT NULL CHECK (variant_text ~ '\S'),
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (version_id, variant_text)
    )""")
    op.execute(r"""
    CREATE TABLE chat_feedback (
        feedback_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        message_id uuid NOT NULL REFERENCES chat_messages(message_id) ON DELETE CASCADE,
        revision integer NOT NULL CHECK (revision > 0),
        rating text NOT NULL CHECK (rating IN ('HELPFUL', 'NOT_HELPFUL')),
        correction text CHECK (correction ~ '\S' AND char_length(correction) <= 500),
        consent_to_review boolean NOT NULL,
        consent_to_train boolean NOT NULL DEFAULT false,
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (message_id, revision),
        CONSTRAINT ck_feedback_consent CHECK (
            consent_to_review OR (correction IS NULL AND NOT consent_to_train)
        )
    )""")
    op.execute(r"""
    CREATE TABLE feedback_reviews (
        review_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        feedback_id uuid NOT NULL REFERENCES chat_feedback(feedback_id) ON DELETE CASCADE,
        review_no integer NOT NULL CHECK (review_no > 0),
        reviewer_id uuid NOT NULL,
        decision text NOT NULL CHECK (decision IN ('APPROVED', 'REJECTED')),
        reason text NOT NULL CHECK (reason ~ '\S'),
        corrected_intent text CHECK (corrected_intent IN (
            'FIND_SLOT', 'ASK_PRICE', 'ASK_SERVICE', 'ASK_LOCATION',
            'ASK_PROCEDURE', 'UPDATE_REQUEST', 'SELECT_OPTION', 'STOP_OR_RESET'
        )),
        reviewed_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (feedback_id, review_no)
    )""")


def downgrade():
    op.drop_table("feedback_reviews")
    op.drop_table("chat_feedback")
    op.drop_table("faq_variants")
    op.drop_table("faq_versions")
    op.drop_table("faq_entries")
