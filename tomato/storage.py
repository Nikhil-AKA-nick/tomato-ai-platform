import time
import os
from sqlalchemy import (
    create_engine,
    Column,
    Table,
    MetaData,
    String,
    Integer,
    JSON,
    select,
    update,
)
from sqlalchemy.pool import StaticPool

metadata = MetaData()
teams = Table(
    "gateway_teams",
    metadata,
    Column("digest", String(64), primary_key=True),
    Column("policy", JSON, nullable=False),
    Column("window", Integer, default=0),
    Column("requests", Integer, default=0),
)


class Store:
    def __init__(self, url):
        options = {}
        if url == "sqlite://":
            options = dict(
                poolclass=StaticPool, connect_args={"check_same_thread": False}
            )
        self.db = create_engine(url, pool_pre_ping=True, **options)
        if url.startswith("sqlite") and url != "sqlite://":
            from sqlalchemy import event

            @event.listens_for(self.db, "connect")
            def sqlite_setup(conn, _):
                conn.execute("PRAGMA busy_timeout=15000")
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute("PRAGMA synchronous=NORMAL")

        metadata.create_all(self.db)
        self.redis = None
        if os.getenv("REDIS_URL"):
            from redis import Redis

            self.redis = Redis.from_url(
                os.environ["REDIS_URL"], socket_timeout=1, socket_connect_timeout=1
            )

    def add(self, digest, policy):
        with self.db.begin() as conn:
            conn.execute(teams.insert().values(digest=digest, policy=policy))

    def authorize(self, digest):
        minute = int(time.time() // 60)
        match = teams.c.digest == digest
        with self.db.begin() as conn:
            policy = conn.scalar(select(teams.c.policy).where(match))
            if policy is None:
                return None, False
            if self.redis:
                with self.redis.pipeline(transaction=True) as pipeline:
                    key = f"rpm:{digest}:{minute}"
                    count, _ = pipeline.incr(key).expire(key, 120).execute()
                    return policy, count <= policy["rpm"]
            conn.execute(
                update(teams)
                .where(match, teams.c.window != minute)
                .values(window=minute, requests=0)
            )
            result = conn.execute(
                update(teams)
                .where(match, teams.c.requests < policy["rpm"])
                .values(requests=teams.c.requests + 1)
            )
            return policy, bool(result.rowcount)
