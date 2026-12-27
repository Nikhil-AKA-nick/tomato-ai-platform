"""Single Redis Streams consumer. Reprocess unacknowledged entries on restart."""

import json
import time
import os
from redis.exceptions import ResponseError
from tomato.ledger import Ledger
from tomato.storage import Store


def main():
    store = Store(os.environ["DATABASE_URL"])
    ledger = Ledger(store)
    consume(store.redis, ledger)


def consume(redis, ledger, once=False):
    try:
        redis.xgroup_create("traces", "writers", "0", mkstream=True)
    except ResponseError as error:
        if "BUSYGROUP" not in str(error):
            raise
    position = "0"
    while True:
        try:
            batches = redis.xreadgroup(
                "writers", "writer-1", {"traces": position}, count=100, block=500
            )
            if not batches or not batches[0][1]:
                position = ">"
                continue
            for entry, fields in batches[0][1]:
                if fields:
                    row = json.loads(fields[b"row"])
                    ledger.put("trace", row, "trace-" + row["request"])
                redis.xack("traces", "writers", entry)
                if once:
                    return
        except Exception as error:
            if once:
                raise
            print("Trace retry", type(error).__name__, flush=True)
            position = "0"
            time.sleep(1)


if __name__ == "__main__":
    main()
