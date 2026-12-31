import json
from functools import lru_cache
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from app.core.config import get_settings


@lru_cache
def get_engine():
    url = get_settings().database_url
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    args = {"check_same_thread": False, "timeout": 30} if url.startswith("sqlite") else {"prepare_threshold": None}
    return create_engine(url, pool_pre_ping=True, connect_args=args)


def new_session() -> Session:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)()


@event.listens_for(Session, "after_begin")
def _apply_rls(session, transaction, connection):
    """For user requests on Postgres, run as the `authenticated` role so RLS applies."""
    claims = session.info.get("claims")
    if claims and connection.dialect.name == "postgresql":
        connection.exec_driver_sql("select set_config('request.jwt.claims', %s, true)", (json.dumps(claims),))
        connection.exec_driver_sql("set local role authenticated")
