import os
import pytest
from tomato.ledger import Cache


@pytest.mark.skipif(
    os.getenv("RUN_EMBEDDINGS") != "true", reason="opt in to model download"
)
def test_vector_boundaries():
    c = Cache()
    a = "What is the refund policy?"
    b = "What is your refund policy?"
    v, _ = c.lookup("A", a, 0.85)
    c.save("A", v, {"ok": True}, 60)
    assert c.lookup("A", b, 0.85)[1]
    assert c.lookup("B", b, 0.85)[1] is None
    assert c.lookup("A", "How can I change delivery address?", 0.96)[1] is None
    c.save("C", v, {"ok": True}, 0)
    assert c.lookup("C", a, 0.9)[1] is None
