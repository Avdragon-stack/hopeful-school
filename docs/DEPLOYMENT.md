# Production deployment

## Recommended topology

DNS/CDN → TLS load balancer/Nginx → 2+ frontend replicas and 2+ Gunicorn API replicas → managed PostgreSQL. Add managed Redis/Celery and private S3-compatible media storage when asynchronous notifications, reports and scanning are enabled. Export JSON logs, metrics and traces to monitored infrastructure.

## First deployment (Linux)

```bash
sudo apt update && sudo apt install -y docker.io docker-compose-plugin postgresql-client
sudo usermod -aG docker "$USER"   # sign out and back in once
sudo mkdir -p /opt/hopeful-school && sudo chown "$USER":"$USER" /opt/hopeful-school
cd /opt/hopeful-school
git clone <repository-url> .
cp .env.example .env
python3 -c 'import secrets; print(secrets.token_urlsafe(64))'
python3 -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
# Put generated values, exact domain/origins and strong PostgreSQL credentials in .env.
docker compose build --pull
docker compose up -d db backend frontend nginx
docker compose exec backend python manage.py migrate --noinput
docker compose exec backend python manage.py createsuperuser
curl -fsS http://127.0.0.1/api/v1/health/
```

Do **not** run `seed_demo` in production. Point DNS at the host and terminate HTTPS with a managed load balancer or Certbot-enabled edge proxy. Change the Nginx host, enable TLS, and redirect port 80 to 443. Keep PostgreSQL and Gunicorn ports private.

## Static/media

Whitenoise serves versioned application static assets. Student documents use the separate `PRIVATE_MEDIA_ROOT` backend and authenticated, object-scoped API downloads; Nginx never exposes that directory. For multi-replica production, replace the local private backend with private object storage, server-side encryption, malware scanning, access logging, lifecycle rules and signed downloads. Do not expose `/media/` or private-media paths from a public bucket.

## Backups and restore

Schedule `scripts/backup_database.sh` using systemd/cron with a dedicated read/backup database role. Upload artifacts to encrypted off-site storage. Recommended retention: 7 daily, 5 weekly, 12 monthly; adapt to school policy. Alert on missed/failed jobs. Quarterly, restore into an isolated environment with `scripts/restore_database.sh`, run migrations and validate record counts and sampled documents. A backup that has not passed a restore drill is not trusted.

## Zero/minimal downtime update

```bash
git pull --ff-only
docker compose build backend frontend
docker compose run --rm backend python manage.py migrate --noinput
docker compose up -d --no-deps backend frontend nginx
curl -fsS https://school.example.edu.et/api/v1/health/
```

Review migrations for lock duration and backfill large tables asynchronously before deployment.

## Monitoring

Monitor HTTP 5xx/latency, login failures/lockouts, DB connections/replication/storage, queue age/failures, payment webhook signature failures, notification delivery, backup age, media malware results and certificate expiry. Redact credentials and national identifiers from logs. Configure error tracking with source maps kept private.
