# Deployment
Use a dedicated GCP trial project with billing enabled, Compute permissions, a default VPC and SSH access. Review costs for the VM, disk, IPv4 and network through January 31. Script is syntax checked only.

1. In Cloud Shell upload tomato-release.zip. Run unzip -o tomato-release.zip -d tomato-release and cd tomato-release.
2. Run bash deploy.sh YOUR_PROJECT_ID. It targets asia-south1-a by default and provisions an e2-standard-2, balanced 40 GB disk and public ports 80 and 443. Review script and type DEPLOY only after checking credit. Supply provider keys in hidden prompts. Choose a dedicated alphanumeric console password. Never share the .env file.
3. The script uses Ubuntu packages, Docker Compose, Caddy and IP-based sslip.io DNS. A stable domain via SITE and reserved IP are preferable. An ephemeral IP can change when the VM is stopped. Keep it running through evaluation. DNS and certificate issuance depend on external services.
4. Verify health, both providers, team provisioning, SDK streaming and chaos in incognito. Check sudo docker compose ps from ~/tomato on the VM. Keep the operator password private. The public hooks can consume real quota. Review provider spending controls before exposure.
5. For future deploys on the same VM the script preserves the Postgres password. Back up the volume before changes. Do not submit untested links.

## Existing VM release
Extract the exact public release in a new directory on the VM. Run bash upgrade.sh from that directory. It expects ~/tomato/.env and the original Compose stack, backs up Compose configuration, tags the current image, builds before replacing the gateway and checks the internal version. It never recreates the database. Verify HTTPS and fresh trace delivery separately. On failure inspect sudo docker compose ps in ~/tomato. Never paste secrets or expanded Compose configuration.
