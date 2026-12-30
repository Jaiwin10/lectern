"""Celery worker. Start with: celery -A app.worker worker -Q lessons,quick

In production run one worker per queue, as docker-compose.yml does.
"""

from __future__ import annotations

from celery import Celery

from . import jobs
from .config import settings

celery = Celery("lectern", broker=settings.redis_url)
celery.conf.update(
    task_ignore_result=True,        # job state lives in the database
    # A job leaves the queue when a worker takes it. If that worker dies, the database notices (db.mark_interrupted) and the
    # lesson goes on from its last finished step. Leaving that to the queue made workers crash whenever Redis restarted.
    task_acks_late=False,
    worker_prefetch_multiplier=1,   # AI jobs are long, so don't hoard them
    broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": 3 * 3600, "socket_connect_timeout": 3},
)


@celery.task(name="lectern.run_job")
def run_job(job_id: str) -> None:
    from . import courses, derived, documents, pipeline, quiz, repair  # noqa: F401  (registers the job handlers)

    jobs.run(job_id)
