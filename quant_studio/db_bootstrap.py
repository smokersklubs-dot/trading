"""Explicit one-shot admin migration for the dedicated local PostgreSQL database.
Runtime roles cannot create schemas/tables or administer the database.
"""
import os
from psycopg import sql,connect as pgconnect
from . import os_queue,warehouse,paper_store,multi_bot_store

def connect():
    return pgconnect(os.environ["DATABASE_URL"],connect_timeout=5)

ROLES={"sklubs_app":"APP_DB_PASSWORD","sklubs_worker":"WORKER_DB_PASSWORD","sklubs_monitor":"MONITOR_DB_PASSWORD"}
TABLES={
 "sklubs_app":{"research_events":"SELECT, INSERT","experiment_jobs":"SELECT, INSERT, UPDATE",
 "private_strategies":"SELECT, INSERT","warehouse_snapshots":"SELECT, INSERT","paper_sessions":"SELECT, INSERT, UPDATE",
 "paper_commands":"SELECT, INSERT","paper_events":"SELECT, INSERT",
 "bot_sessions":"SELECT, INSERT, UPDATE","bot_commands":"SELECT, INSERT","bot_events":"SELECT, INSERT","worker_status":"SELECT","monitor_status":"SELECT"},
 "sklubs_worker":{"experiment_jobs":"SELECT, UPDATE","warehouse_snapshots":"SELECT","worker_status":"SELECT, INSERT, UPDATE"},
 "sklubs_monitor":{"monitor_status":"SELECT, INSERT, UPDATE"}
}

def main():
    secrets={r:os.environ[k] for r,k in ROLES.items()}
    if any(len(p)<24 or not p.isascii() or not p.isalnum() for p in secrets.values()) or len(set(secrets.values()))!=3:
        raise ValueError("Use three distinct >=24-character alphanumeric runtime secrets")
    if os.getenv("SKLUBS_SCHEMA_MANAGED")=="1":raise ValueError("Admin migration must not skip migrations")
    with connect() as db:
        if db.execute("SELECT current_database(),current_user").fetchone()!=("trading","trading"):
            raise ValueError("Unexpected dedicated database or administrator")
    os_queue.migrate(connect);warehouse.migrate(connect);paper_store.migrate(connect);multi_bot_store.migrate(connect)
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(7192031)")
        for table in ("worker_status","monitor_status"):
            db.execute(sql.SQL("CREATE TABLE IF NOT EXISTS {} (id INTEGER PRIMARY KEY CHECK(id=1), updated_at TIMESTAMPTZ NOT NULL DEFAULT now(), state TEXT NOT NULL)").format(sql.Identifier(table)))
        db.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
        db.execute("REVOKE CONNECT,TEMPORARY ON DATABASE trading FROM PUBLIC")
        for role,password in secrets.items():
            ident=sql.Identifier(role)
            row=db.execute("SELECT rolname FROM pg_roles WHERE rolname=%s",(role,)).fetchone()
            if row is None:
                db.execute(sql.SQL("CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS").format(ident))
            # Refuse pre-existing elevated/membership roles rather than silently repurpose them.
            flags=db.execute("SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls FROM pg_roles WHERE rolname=%s",(role,)).fetchone()
            memberships=db.execute("SELECT count(*) FROM pg_auth_members WHERE member=(SELECT oid FROM pg_roles WHERE rolname=%s)",(role,)).fetchone()[0]
            if any(flags) or memberships:raise ValueError("Unexpected privileged runtime role")
            db.execute(sql.SQL("ALTER ROLE {} LOGIN NOINHERIT PASSWORD {}").format(ident,sql.Literal(password)))
            db.execute(sql.SQL("GRANT CONNECT ON DATABASE trading TO {}").format(ident))
            db.execute(sql.SQL("REVOKE ALL ON SCHEMA public FROM {}").format(ident))
            db.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(ident))
            db.execute(sql.SQL("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {}").format(ident))
            db.execute(sql.SQL("REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM {}").format(ident))
            for table,privileges in TABLES[role].items():
                db.execute(sql.SQL("GRANT "+privileges+" ON TABLE {} TO {}").format(sql.Identifier(table),ident))
        for seq in ("research_events_id_seq","paper_commands_id_seq","paper_events_id_seq","bot_commands_id_seq","bot_events_id_seq"):
            db.execute(sql.SQL("GRANT USAGE ON SEQUENCE {} TO sklubs_app").format(sql.Identifier(seq)))
    print("F08 schema and runtime roles ready (no credentials printed)")
if __name__=="__main__":main()
