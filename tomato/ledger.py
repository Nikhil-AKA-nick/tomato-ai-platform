from tomato.demo import scope
import json, time, threading, queue, uuid, os
from sqlalchemy import Table, Column, String, JSON, Float, select, delete, update
from tomato.storage import metadata, teams

records = Table(
    "records",
    metadata,
    Column("id", String, primary_key=True),
    Column("kind", String, index=True),
    Column("stamp", Float),
    Column("data", JSON),
)


class Ledger:
    def __init__(self, store):
        self.db = store.db
        self.stream = store.redis if os.getenv("TRACE_STREAM") == "on" else None
        self.lock = threading.RLock()
        self.events = queue.Queue(5000)
        self.dropped = 0
        threading.Thread(target=self.consume, daemon=True).start()

    def put(self, kind, data, key=None):
        key = key or uuid.uuid4().hex
        if scope.get() and kind in ("prompt", "run", "active"):
            kind = kind + "-" + scope.get()[:16]
            key = kind if key == "production" else key
        with self.lock, self.db.begin() as c:
            c.execute(delete(records).where(records.c.id == key))
            c.execute(
                records.insert().values(id=key, kind=kind, stamp=time.time(), data=data)
            )
        return key

    def rows(self, kind, limit=100):
        query = select(records)
        if scope.get():
            if kind in ("prompt", "run", "active"):
                kind = kind + "-" + scope.get()[:16]
            elif kind in ("trace", "refund"):
                query = query.where(
                    records.c.data["team"].as_string() == scope.get()[:16]
                )
            else:
                return []

        with self.lock, self.db.connect() as c:
            return [
                dict(r.data, id=r.id, stamp=r.stamp)
                for r in c.execute(
                    query.where(records.c.kind == kind)
                    .order_by(records.c.stamp.desc())
                    .limit(limit)
                )
            ]

    def get(self, key):
        with self.db.connect() as conn:
            return conn.scalar(select(records.c.data).where(records.c.id == key))

    def spend(self, start, end):
        totals = {}
        with self.db.connect() as conn:
            for row in conn.scalars(
                select(records.c.data).where(
                    records.c.kind == "trace",
                    records.c.stamp >= start,
                    records.c.stamp < end,
                )
            ):
                team = row["team"]
                if scope.get() and team != scope.get()[:16]:
                    continue
                totals[team] = totals.get(team, 0) + row["cost"]
        return totals

    def change(self, key, fn):
        with self.lock, self.db.begin() as c:
            match = teams.c.digest == key
            p = c.scalar(select(teams.c.policy).where(match).with_for_update())
            if p is None:
                raise KeyError()
            fn(p)
            c.execute(update(teams).where(match).values(policy=p))
            return p

    def list_teams(self):
        with self.db.connect() as c:
            query = select(teams)
            if scope.get():
                query = query.where(teams.c.digest == scope.get())
            return [
                dict(r.policy, id=r.digest[:16])
                for r in c.execute(query)
                if scope.get() or not r.policy.get("demo")
            ]

    def resolve(self, short):
        if scope.get():
            return scope.get() if short == scope.get()[:16] else None
        with self.db.connect() as c:
            return c.scalar(
                select(teams.c.digest).where(teams.c.digest.startswith(short))
            )

    def emit(self, row):
        try:
            self.events.put_nowait(row)
        except queue.Full:
            self.dropped += 1

    def consume(self):
        while True:
            row = self.events.get()
            for attempt in range(3):
                try:
                    if self.stream is not None:
                        self.stream.xadd(
                            "traces", {"row": json.dumps(row)}, maxlen=50000
                        )
                    else:
                        self.put("trace", row)
                    break
                except Exception:
                    time.sleep(0.1)
            else:
                self.dropped += 1
            self.events.task_done()


class Cache:
    def __init__(self):
        self.items = []
        self.encoder = None
        self.lock = threading.Lock()
        self.enabled = os.getenv("EMBEDDINGS", "off") == "on"

    def lookup(self, scope, text, threshold):
        with self.lock:
            if self.encoder is None:
                from fastembed import TextEmbedding

                self.encoder = TextEmbedding("BAAI/bge-small-en-v1.5", threads=2)
            vec = next(self.encoder.embed([text]))
            self.items = [i for i in self.items if i[0] > time.time()]
            best = max(
                (
                    (float(vec @ v), j)
                    for j, (_, s, v, _) in enumerate(self.items)
                    if s == scope
                ),
                default=(-1, -1),
            )
            return vec, self.items[best[1]][3] if best[0] >= threshold else None

    def save(self, scope, vec, result, ttl):
        with self.lock:
            self.items = self.items[-499:] + [(time.time() + ttl, scope, vec, result)]
