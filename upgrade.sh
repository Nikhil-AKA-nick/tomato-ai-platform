#!/usr/bin/env bash
# Run from the extracted release on the existing VM.
set -euo pipefail
cd "$(dirname "$0")"
target="$HOME/tomato"
test -s "$target/.env"
test -s "$target/compose.yaml"
# Keep a private rollback copy without changing the original secrets or volumes.
backup=$(mktemp -d "$HOME/tomato-backup-XXXXXX")
echo "Previous config: $backup"
cp "$target/compose.yaml" "$backup/"
sudo docker image tag tomato-gateway:latest tomato-gateway:previous
cp gateway.py requirements.txt Dockerfile compose.yaml .dockerignore "$target/"
mkdir -p "$target/tomato" "$target/web"
cp tomato/*.py "$target/tomato/"
cp web/* "$target/web/"
cd "$target"
rollback(){
  echo "Restoring prior gateway"
  cp "$backup/compose.yaml" compose.yaml
  sudo docker image tag tomato-gateway:previous tomato-gateway:latest
  if [[ "${switch_started:-0}" == 1 ]]; then
    sudo docker compose up -d --no-build --no-deps --force-recreate gateway
  fi
}
trap rollback ERR
sudo docker compose config -q
sudo docker compose build gateway
switch_started=1
sudo docker compose up -d --no-deps --no-build gateway trace-worker
sudo docker compose exec -T gateway python - <<'PY'
import time,urllib.request,json
for _ in range(40):
    try:
        with urllib.request.urlopen("http://localhost:8000/health",timeout=2) as r:
            state=json.load(r)
        if state.get("version")=="2.0" and state["configured_providers"]==2:
            print(state)
            break
    except OSError:
        pass
    time.sleep(1)
else:
    raise SystemExit("Health check failed")
PY
trap - ERR
sudo docker compose ps
