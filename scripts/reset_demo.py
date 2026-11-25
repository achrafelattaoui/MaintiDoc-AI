#!/usr/bin/env python3
"""Reset demo state: remove post-seed tickets (INC > 130) and their approvals.

Historical tickets (INC-104, INC-117, INC-125, INC-130) are preserved.
Run before or after a demo to restore a clean state.
"""
from __future__ import annotations

import os
import sys

HISTORICAL_IDS = ("INC-104", "INC-117", "INC-125", "INC-130")


def main() -> None:
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError:
        print("ERROR: psycopg not available. Run: uv pip install psycopg[binary]")
        sys.exit(1)

    host = os.getenv("POSTGRES_HOST", "127.0.0.1")
    port = int(os.getenv("POSTGRES_PORT", "5432"))
    dbname = os.getenv("POSTGRES_DB", "maintidoc")
    user = os.getenv("POSTGRES_USER", "maintidoc_user")
    password = os.getenv("POSTGRES_PASSWORD", "maintidoc_password")

    print(f"Connexion a {host}:{port}/{dbname}...")
    with psycopg.connect(
        host=host, port=port, dbname=dbname, user=user, password=password, row_factory=dict_row
    ) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM tickets;")
            before = cur.fetchone()["n"]
            print(f"Tickets avant reset : {before}")

            # Delete demo approvals linked to non-historical tickets
            cur.execute(
                "DELETE FROM approvals WHERE ticket_id != ALL(%s) AND ticket_id IS NOT NULL;",
                (list(HISTORICAL_IDS),),
            )
            deleted_approvals = cur.rowcount
            print(f"Approbations supprimees : {deleted_approvals}")

            # Delete demo tickets (non-historical)
            cur.execute(
                "DELETE FROM tickets WHERE ticket_id != ALL(%s);",
                (list(HISTORICAL_IDS),),
            )
            deleted_tickets = cur.rowcount
            print(f"Tickets supprimes : {deleted_tickets}")

            conn.commit()

            cur.execute("SELECT COUNT(*) AS n FROM tickets;")
            after = cur.fetchone()["n"]
            print(f"Tickets apres reset : {after}")

            cur.execute("SELECT ticket_id FROM tickets ORDER BY ticket_id;")
            remaining = [r["ticket_id"] for r in cur.fetchall()]
            print(f"Tickets restants : {remaining}")

            if set(remaining) != set(HISTORICAL_IDS):
                print("ERREUR: Les tickets historiques ne sont pas intacts!")
                sys.exit(1)
            print("OK: 4 tickets historiques preserves, demo reinitialise.")


if __name__ == "__main__":
    main()
