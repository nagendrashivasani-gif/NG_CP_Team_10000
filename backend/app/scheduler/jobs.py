"""APScheduler job definitions with overlap prevention and sync logging."""

from apscheduler.schedulers.background import BackgroundScheduler

from ..database import db_session
from ..engine.crawler import run_discovery_cycle
from ..services.email_service import notify_admin_sync_failure


def run_source_sync_job() -> None:
    """Scheduled 6-hour sync across official portals, RSS feeds, APIs, and expiry checks."""
    try:
        with db_session() as conn:
            run_discovery_cycle(
                conn,
                crawl_live=True,
                max_sources=8,
                use_search_engine=True,
                use_feeds_and_apis=True,
            )
    except Exception as exc:
        notify_admin_sync_failure(str(exc), "scheduled_sync")


def run_expiry_check_job() -> None:
    """Scheduled daily check to close expired opportunities and notify closing-soon items."""
    with db_session() as conn:
        run_discovery_cycle(
            conn,
            crawl_live=False,
            use_search_engine=False,
            use_feeds_and_apis=False,
        )


def configure_scheduler(scheduler: BackgroundScheduler) -> None:
    """Register non-overlapping scheduled jobs on the shared APScheduler instance."""
    scheduler.add_job(
        run_source_sync_job,
        "interval",
        hours=6,
        id="official_source_sync",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        run_expiry_check_job,
        "interval",
        hours=24,
        id="daily_expiry_check",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
