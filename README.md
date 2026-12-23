# MassMedia Manager

MassMedia Manager is a single-workspace publishing console for Instagram Professional accounts. It has a React + Tailwind UI, a FastAPI service, PostgreSQL persistence, and Celery workers backed by Redis. It uses Meta's official **Instagram API with Instagram Login**. It never asks for or stores Instagram passwords.

## Project map

```text
frontend/       React + Vite + Tailwind application
backend/app/    FastAPI routes, SQLAlchemy models, Meta OAuth/API client, Celery jobs
backend/alembic/ PostgreSQL migrations
infra/          Docker Compose and local deployment notes
docs/           Architecture, database model and publishing-state notes
```

The schema is centered on `workspaces → instagram_accounts`, `media_assets`, `campaigns → publish_jobs → publications`, and `insight_snapshots`. Each selected account receives its own unique job (`campaign_id`, `account_id`), so a campaign can publish to up to 1,000 connected accounts and each result is tracked independently.

## Meta setup

1. Create a Meta app with Instagram API with Instagram Login and configure its Business Login redirect URI as `https://YOUR_HOST/api/oauth/callback`.
2. Request the documented Instagram Login scopes `instagram_business_basic` and `instagram_business_content_publish`. Insights are queried only when the connected app/account has the permissions Meta requires for the selected login product; configure an additional Insights scope only after Meta enables it for that product. Instagram's current docs require Advanced Access for accounts outside your own/test assets.
3. Set the Instagram App ID and secret in the backend environment. Use HTTPS in deployed environments and a stable OAuth callback URL.
4. Configure durable, private S3-compatible storage before live publishing. Set `S3_BUCKET`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION`, and `S3_PUBLIC_ENDPOINT_URL`. Meta fetches publishing media from an expiring, signed URL, so the signed endpoint must be reachable by Meta over HTTPS. In local development, Reel and cover uploads can instead be stored in the persistent Docker `media_data` volume for drafts; local files are never treated as publishable URLs. Reel uploads are capped at 300 MB and cover images at 8 MB; Reel covers must be JPEG.
5. Set a strong `TOKEN_ENCRYPTION_KEY` (Fernet key), `SESSION_SECRET`, and admin credentials. Never commit `.env`.

Meta's supported flow exchanges an authorization code for a short-lived token, exchanges that token server-side for a 60-day token, and encrypts it before storing it. A Celery beat task refreshes still-valid long-lived tokens ahead of expiry. Reconnect is required after a token expires or is revoked.

## Local development

Copy `.env.example` to `.env`, replace every `change-me` value, and fill in Meta and object storage settings when ready for live publishing. Local API mode is enabled by default (`VITE_PREVIEW_MODE=false`); with `LOCAL_MEDIA_STORAGE=true`, you can log in, upload Reels and save campaign drafts before Meta or S3 setup. Publishing and account OAuth stay disabled until the official Meta app and publicly reachable S3-compatible media storage are configured. Generate the encryption/session secrets with:

```sh
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Use the first output for `TOKEN_ENCRYPTION_KEY` and the second for `SESSION_SECRET`. Then:

```sh
docker compose up --build
```

Open `http://localhost:5173`. Sign in with `ADMIN_USERNAME` and `ADMIN_PASSWORD` from `.env`. The API is at `http://localhost:8001`; API docs are at `http://localhost:8001/docs`. PostgreSQL migrations run in the API container. The frontend uses the signed, HttpOnly session cookie created by the login endpoint; it does not contain a Meta token or workspace secret.

Set `VITE_PREVIEW_MODE=true` only when you intentionally want the sample-data preview. The default local setup uses the API and real database. Local media uploads and drafts are persisted in the Docker volume; Instagram OAuth requires your own Meta app credentials, and live publishing additionally requires public S3-compatible storage. The app does not create fake accounts or claim a post was published when Meta is not configured.

Follow [the Meta go-live checklist](docs/meta-go-live-checklist.md) to configure the app, account permissions, storage, and first authorized test post.

## Publishing behavior

- A campaign creates one durable `publish_jobs` row per selected account. The unique campaign/account constraint prevents duplicate queue rows.
- One uploaded Reel is fanned out as one separately authorized post per selected account. The campaign records the operator's confirmation that they have permission to publish from every selected account and rights to the media.
- Each worker checks the account's live `content_publishing_limit` before publishing and fails closed if Meta does not return complete quota data. It creates a Reels container, polls processing status, then uses Meta's `media_publish` endpoint.
- Publishing runs with bounded worker concurrency and per-account locks. Meta `Retry-After` values are honored with jittered backoff. A successful job is terminal and redelivery is a no-op. If the final publish request has an ambiguous outcome, the job becomes `needs_review` and is **not** retried automatically.
- Manual retries are limited to known safe failures. Before retrying, the API reconciles any existing publication record so a completed post is not sent a second time.
- The app uses the official Meta API and does not rotate IPs, automate Instagram's website, or try to disguise account relationships. These safeguards reduce operational mistakes; they cannot guarantee how Meta's anti-spam systems will classify a campaign.
- Account tokens are encrypted at rest and never returned from an API route. Expired/revoked tokens pause that account's jobs and surface a reconnect state.
- `GET /api/queue` reports pending, processing, published, failed, and review-needed jobs. The UI polls it while a campaign is active.
- Analytics are read from authorised Meta Insights endpoints only. Missing permissions/metrics are returned as unavailable; no estimates are substituted.

## API outline

`POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/session`; `GET /api/oauth/start`, `GET /api/oauth/callback`; `GET|PATCH|DELETE /api/accounts/{id}`; `POST /api/assets` (multipart, `kind=video|cover`); `GET|POST /api/campaigns`; `GET /api/campaigns/{id}/progress`; `GET /api/queue`; `GET /api/analytics`; `POST /api/campaigns/{id}/retry` (known failed jobs only); `POST /api/queue/{id}/resolve` (operator confirms an uncertain job's outcome).

## Operational notes

The Compose stack is a single-workspace starter. Before exposing it to a broader organization, add role-based workspace membership, audited operator actions, managed secrets, TLS/reverse proxy, object lifecycle rules, database backups, monitoring, and Meta webhook verification if webhook-driven status refresh is desired. The built-in admin session is HttpOnly, signed, and same-site; configure a unique session secret and HTTPS. No API keys or Meta secrets belong in the browser build.

Meta references used for this implementation:

- [Business Login for Instagram](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-instagram-login/business-login)
- [Instagram content publishing](https://developers.facebook.com/documentation/instagram-platform/content-publishing)
- [Instagram Insights API reference](https://developers.facebook.com/docs/insights/references/)

