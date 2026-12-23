MassMedia Manager - Phase 2 Worker Recovery patch

This patch script modifies only the user's local source files when they run it from the MassMedia Manager project root:
  backend/app/tasks.py
  backend/app/celery_app.py

It reads but does not overwrite:
  backend/app/services/job_leases.py

Before changing files it creates a timestamped backup folder in the project root.
It aborts if expected code anchors are missing or if Phase 2 code already exists.
It does NOT run Alembic, modify the database, build Docker images, or start containers.

HOW TO USE
1. Copy apply_phase2_worker_recovery.py into the MassMedia Manager project root,
   alongside docker-compose.yml.
2. Open PowerShell in that project root.
3. Run:
     python .\apply_phase2_worker_recovery.py
4. If it reports "Phase 2 source patch applied", run syntax checks:
     python -m py_compile .\backend\app\tasks.py
     python -m py_compile .\backend\app\celery_app.py
     python -m compileall -q .\backend\app
5. Review the diff in VS Code before rebuilding Docker.

IMPORTANT SAFETY NOTES
- The recovery task will requeue expired jobs in queued/scheduled/preparing states.
- Expired jobs in publishing state are moved to needs_review, never automatically republished.
- The patch renews a lease before key Meta operations and releases it in task cleanup.
- The lease expiry is a recovery timeout, not a heartbeat. Keep outbound Meta HTTP calls bounded by timeouts.
- Test first with non-live jobs. Do not run a real campaign as the first test.
