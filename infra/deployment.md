# Deployment notes

The root `docker-compose.yml` is a local single-workspace stack. It starts PostgreSQL, Redis, FastAPI, Celery worker/beat and the built React frontend. API/worker images apply Alembic migrations before the API starts.

For a production deployment:

- Put the app behind HTTPS on one site and set the exact browser origin in `FRONTEND_ORIGIN`.
- Set `SESSION_HTTPS_ONLY=true`; use unique random session and encryption keys. Store Meta, database, and object-store secrets in the deployment secret manager.
- Register the exact public `META_REDIRECT_URI` in the Meta App Dashboard. App Review/Advanced Access is needed when connecting accounts outside app roles/test assets.
- Use a durable private S3-compatible bucket. Configure a publicly reachable HTTPS signing endpoint so Meta can fetch media. Set bucket lifecycle rules and appropriate retention.
- Keep Postgres backups, Redis persistence, monitoring and structured application logs. Redis contains Celery work and short-lived OAuth state; Postgres is the source of truth for job outcomes.
- Start with `CELERY_WORKER_CONCURRENCY=2`. Scale workers gradually while monitoring Meta API responses and honoring `Retry-After`; retain per-account locks and quota checks. Do not add blind retries around ambiguous `/media_publish` outcomes or IP-rotation behavior intended to hide traffic.
- Keep the app in live mode only after Meta OAuth, permissions, object storage and API access are configured. Preview data is for interface review and cannot publish.

