#!/usr/bin/env bash
# Run in Google Cloud Shell from the extracted repository.
set -euo pipefail
project=${1:?Use bash deploy.sh PROJECT_ID}
zone=${ZONE:-asia-south1-a}
vm=tomato-platform
gcloud config set project "$project"
echo "Creates a billed e2-standard-2 VM, 40GB balanced boot disk and public 80/443 rule in $project $zone."
read -rp 'After checking trial credit and cost, type DEPLOY to continue: ' response
[[ $response == DEPLOY ]] || exit 1
gcloud services enable compute.googleapis.com
if ! gcloud compute instances describe "$vm" --zone "$zone" >/dev/null 2>&1; then
 gcloud compute instances create "$vm" --zone "$zone" --machine-type=e2-standard-2 --image-family=ubuntu-2404-lts-amd64 --image-project=ubuntu-os-cloud --boot-disk-type=pd-balanced --boot-disk-size=40GB --no-service-account --no-scopes --tags=tomato-web
fi
if ! gcloud compute firewall-rules describe tomato-web >/dev/null 2>&1; then
 gcloud compute firewall-rules create tomato-web --allow=tcp:80,tcp:443 --target-tags=tomato-web --network=default
fi
ip=$(gcloud compute instances describe "$vm" --zone "$zone" --format='get(networkInterfaces[0].accessConfigs[0].natIP)')
host=${SITE:-$ip.sslip.io}
remote(){ gcloud compute ssh "$vm" --zone "$zone" --command "$1"; }
for trial in {1..15}; do
 if remote 'mkdir -p ~/tomato && chmod 700 ~/tomato'; then break; fi
 sleep 5
done
umask 077
temp=$(mktemp -d)
trap 'rm -f "$temp/settings" "$temp/app.tar.gz" && rmdir "$temp"' EXIT
read -rsp "Groq key: " groq; echo
read -rsp "Gemini key: " gemini; echo
read -rsp "Choose a unique evaluator console password (16+ alphanumeric characters): " admin; echo
[[ $admin =~ ^[a-zA-Z0-9]{16,}$ && -n $groq && -n $gemini ]] || exit 1
cat > "$temp/settings" <<EOF
GROQ_API_KEY=$groq
GROQ_MODEL=openai/gpt-oss-20b
GEMINI_API_KEY=$gemini
GEMINI_MODEL=gemini-3.5-flash-lite
ADMIN_PASSWORD=$admin
SITE=$host
EOF
tar czf "$temp/app.tar.gz" gateway.py tomato/*.py web/* requirements.txt compose.yaml Caddyfile Dockerfile .dockerignore
gcloud compute scp --zone "$zone" "$temp/settings" "$temp/app.tar.gz" "$vm:~/tomato/"
remote 'set -eu
cd ~/tomato
umask 077
tar xzf app.tar.gz
if test -f .env; then grep "^POSTGRES_PASSWORD=" .env >> settings; else echo "POSTGRES_PASSWORD=$(openssl rand -hex 24)" >> settings; fi
mv settings .env
chmod 600 .env
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y docker.io docker-compose-v2
sudo systemctl enable --now docker
sudo docker compose up --build -d
sudo docker compose ps'
echo "Check https://$host and verify in incognito before submitting."
curl --retry 15 --retry-delay 6 --retry-all-errors -fsS "https://$host/health"
curl -fsS "https://$host/api/eval/providers"
