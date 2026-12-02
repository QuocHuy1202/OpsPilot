"""Durable Redis + PostgreSQL background worker for Multi-Agent investigations."""

import asyncio
import signal
from uuid import UUID

import redis.asyncio as aioredis
import structlog
from sqlalchemy import select

from app.agent.runner import run_investigation_by_id
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.models import Investigation
from app.db.session import get_session_factory

QUEUE_KEY = "opspilot:investigations:queue"
WORKER_CONCURRENCY = 2


async def enqueue_investigation(investigation_id: UUID) -> None:
    """Push an investigation job ID onto the durable Redis queue."""
    settings = get_settings()
    client = aioredis.from_url(settings.redis_url, decode_responses=True)  # type: ignore[no-untyped-call]
    try:
        await client.rpush(QUEUE_KEY, str(investigation_id))
    finally:
        await client.aclose()


async def _recover_pending_jobs(redis_client: aioredis.Redis) -> None:
    """Re-enqueue any QUEUED or INTERRUPTED investigations on worker startup."""
    factory = get_session_factory()
    async with factory() as session:
        rows = (
            (
                await session.execute(
                    select(Investigation.id).where(
                        Investigation.status.in_(("QUEUED", "INTERRUPTED"))
                    )
                )
            )
            .scalars()
            .all()
        )
        for inv_id in rows:
            await redis_client.rpush(QUEUE_KEY, str(inv_id))  # type: ignore[misc]


async def worker_loop() -> None:
    """Poll Redis queue with bounded concurrency and graceful shutdown."""
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = structlog.get_logger("opspilot.worker")

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    redis_client = aioredis.from_url(settings.redis_url, decode_responses=True)  # type: ignore[no-untyped-call]
    await _recover_pending_jobs(redis_client)
    sem = asyncio.Semaphore(WORKER_CONCURRENCY)
    active_tasks: set[asyncio.Task[None]] = set()
    factory = get_session_factory()

    logger.info("investigation_worker_started", queue=QUEUE_KEY, concurrency=WORKER_CONCURRENCY)

    async def _process(inv_id_str: str) -> None:
        async with sem:
            try:
                inv_id = UUID(inv_id_str)
                await run_investigation_by_id(inv_id, session_factory=factory)
            except Exception as exc:
                logger.error("investigation_worker_job_failed", error=type(exc).__name__)

    try:
        last_sched_check = 0.0
        loop_clock = asyncio.get_running_loop()
        while not stop_event.is_set():
            now_mono = loop_clock.time()
            if now_mono - last_sched_check >= 30.0:
                last_sched_check = now_mono
                try:
                    from app.monitoring.service import run_due_scheduled_jobs

                    async with factory() as sched_session:
                        await run_due_scheduled_jobs(
                            sched_session, worker_id="investigation-worker"
                        )
                except Exception as exc:
                    logger.warning("scheduled_job_tick_failed", error=type(exc).__name__)
            try:
                item = await redis_client.blpop([QUEUE_KEY], timeout=2)
            except Exception:
                await asyncio.sleep(1.0)
                continue
            if not item:
                continue
            _, inv_id_str = item
            task = asyncio.create_task(_process(str(inv_id_str)))
            active_tasks.add(task)
            task.add_done_callback(active_tasks.discard)
    finally:
        if active_tasks:
            await asyncio.gather(*active_tasks, return_exceptions=True)
        await redis_client.aclose()
        logger.info("investigation_worker_stopped")


if __name__ == "__main__":
    asyncio.run(worker_loop())
