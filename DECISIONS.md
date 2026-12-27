# Initial decisions
Prefer Compose on a trial VM to support continuous consumers and local embeddings. Verify credits before provisioning. Keep relational data and vectors in PostgreSQL to simplify backup. Use Redis for shared short-lived state. Local prototype dictionaries are temporary and unsuitable for multiple processes.
