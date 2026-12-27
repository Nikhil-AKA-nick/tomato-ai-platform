import pytest
from tomato.worker import consume
from tomato.storage import Store
from tomato.ledger import Ledger


def test_stream_replay(tmp_path, monkeypatch):
    fakeredis = pytest.importorskip("fakeredis")
    monkeypatch.setenv("TRACE_STREAM", "on")
    store = Store("sqlite:///" + str(tmp_path / "stream.db"))
    store.redis = fakeredis.FakeRedis()
    db = Ledger(store)
    for _ in range(2):
        db.emit({"request": "same", "tokens": 7})
        db.events.join()
        assert db.dropped == 0
        consume(store.redis, db, once=True)
    assert len(db.rows("trace")) == 1
    assert store.redis.xpending("traces", "writers")["pending"] == 0
