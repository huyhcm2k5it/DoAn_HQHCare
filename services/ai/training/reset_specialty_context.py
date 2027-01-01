"""Expire only active navigation sessions before rolling back to older code."""

import argparse

from sqlalchemy import text

from app.db.connection import database

MATCH = """session_id IN (SELECT session_id FROM chat_session_slots
WHERE dialogue_context ? 'navigation' AND dialogue_context->'navigation' <> 'null'::jsonb)
AND expires_at > clock_timestamp()"""


def expire(engine, *, apply=False):
    with engine.begin() as conn:
        if apply:
            return conn.execute(
                text(
                    "UPDATE chat_sessions SET expires_at=clock_timestamp() WHERE "
                    + MATCH
                )
            ).rowcount
        return conn.scalar(text("SELECT count(*) FROM chat_sessions WHERE " + MATCH))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--apply", action="store_true")
    args = p.parse_args()
    from app.local import configure

    configure()
    engine = database()
    try:
        print(
            {
                "affected_sessions": expire(engine, apply=args.apply),
                "applied": args.apply,
            }
        )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
