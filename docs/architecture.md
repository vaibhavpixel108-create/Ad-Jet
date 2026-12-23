# Architecture and data model

## Request and publishing flow

```mermaid
flowchart LR
  Browser[React + Tailwind] -->|same-site session cookie| API[FastAPI]
  API --> DB[(PostgreSQL)]
  API --> R[(Redis)]
  API --> S3[(Private object storage)]
  API -->|Business Login for Instagram| Meta[Meta OAuth / Instagram API]
  DB -->|one PublishJob per account| R
  R --> C[Celery workers]
  C --> DB
  C --> S3
  C -->|Reel container, status, quota, publish| Meta
  C -->|authorised insights| Meta
```

The browser only receives account and campaign display fields. Long-lived Meta tokens are encrypted with Fernet before persistence and are decrypted only in the API/worker process. S3 objects remain private; workers create short-lived signed URLs when Meta needs to fetch media.

## PostgreSQL entities

| Table | Purpose and key fields |
| --- | --- |
| `workspaces` | Single-workspace boundary; string primary key and display name. |
| `instagram_accounts` | Unique `(workspace_id, ig_user_id)`; profile, niche, follower count, account type, token ciphertext/expiry, granted permissions and connection state. |
| `media_assets` | Workspace-owned video/cover object key, original filename, content type, byte size and creation time. Object keys are unique. |
| `campaigns` | Caption, selected account IDs, video/cover references, schedule and lifecycle status. |
| `publish_jobs` | One row per target account, with Meta container ID, final media ID, attempt counts and errors. Unique `(campaign_id, account_id)` prevents duplicate jobs. |
| `publications` | Confirmed Instagram media ID and publish time. Unique `job_id` prevents duplicate history entries. |
| `insight_snapshots` | Meta-returned metrics, optional publication reference, source/time, and reason when a metric is unavailable. |

The schema is implemented in `backend/app/models.py` and created by the initial Alembic migration. Indexes cover account connection state, campaign state, job status/due time, workspace history and insight timestamps.

## Per-account job lifecycle

```text
scheduled / queued → preparing → publishing → published
                         │              ├─ known API failure → failed (bounded retry when safe)
                         │              └─ uncertain response → needs_review
                         ├─ expired/invalid token → paused → reauthorization → queued
                         └─ unprocessable/expired container → failed
```

Before the final publish call, the worker commits `publishing`. Successful jobs are terminal and redelivery is a no-op. A final request with an uncertain network/server outcome is moved to `needs_review`; the operator must confirm whether Instagram published it before the system can retry. That boundary is necessary because Instagram's publish endpoint does not offer an idempotency key.

## Scaling boundary

The account list and campaign form load up to 1,000 accounts in one workspace. Campaign creation commits up to 1,000 independently addressable jobs and sends them through Redis to Celery workers. Worker concurrency is configurable in Compose. PostgreSQL stores the durable state; Redis is the queue and short-lived OAuth-state/worker-lock store. Object storage is external and should use a CDN or public signed endpoint reachable by Meta.

Worker concurrency defaults to 2 (`CELERY_WORKER_CONCURRENCY`) and each account has a distributed publish lock so two campaigns cannot publish concurrently from the same profile. Quota data is checked from Meta before publication and missing/incomplete data stops that account's job. Temporary API throttles honor `Retry-After`; ambiguous final publish outcomes stay in review and are never blindly retried. These controls prevent avoidable duplicate work and respect returned limits, but cannot promise how Meta will classify or distribute content.
