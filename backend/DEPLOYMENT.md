# SkillOrbit Backend Deployment Notes

## Single-Worker Requirement (`--workers 1`)

The FastAPI backend uses an in-process `APScheduler` `BackgroundScheduler` (`app/scheduler/jobs.py`) configured in `app/main.py` lifespan:
- `official_source_sync`: runs every **6 hours** (`max_instances=1`, `coalesce=True`)
- `daily_expiry_check`: runs every **24 hours** (`max_instances=1`, `coalesce=True`)

Because there is no distributed scheduler lock in this phase, **always deploy Uvicorn with exactly one worker** to prevent duplicate scheduler instances:

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```
