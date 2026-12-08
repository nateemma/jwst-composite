"""How much work to run at once, and running it in worker processes."""

from __future__ import annotations

import logging
import multiprocessing
import os
from collections.abc import Callable, Sequence
from concurrent.futures import FIRST_COMPLETED, Future, ProcessPoolExecutor, wait

log = logging.getLogger(__name__)

MEMORY_FRACTION = 0.6  # of physical RAM that parallel workers may plan to use


def total_memory() -> int:
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (ValueError, OSError, AttributeError):  # pragma: no cover - non-POSIX
        return 16 * 2**30


def cpu_count() -> int:
    return os.cpu_count() or 1


def auto_jobs(tasks: int, bytes_per_job: int, requested: int | None = None) -> int:
    """Number of tasks to run at once.

    ``requested`` (from ``--jobs``) wins when given. Otherwise: no more than the CPU cores,
    the tasks, or what fits in MEMORY_FRACTION of RAM at ``bytes_per_job`` each.
    """
    if tasks <= 1:
        return 1
    if requested:
        return max(1, min(requested, tasks))
    by_memory = int(total_memory() * MEMORY_FRACTION // max(bytes_per_job, 1))
    return max(1, min(cpu_count(), tasks, by_memory))


def executor(jobs: int) -> ProcessPoolExecutor:
    # "spawn": workers start clean (no inherited locks or large arrays from the parent)
    return ProcessPoolExecutor(max_workers=jobs, mp_context=multiprocessing.get_context("spawn"))


def wait_first(futures):
    """(done, pending) once at least one of ``futures`` has finished."""
    return wait(futures, return_when=FIRST_COMPLETED)


def run_parallel(calls: Sequence[tuple[Callable, tuple]], jobs: int,
                 on_done: Callable[[int, object], None] | None = None) -> list:
    """Run ``fn(*args)`` for each call in worker processes; results in call order.

    The first exception is raised after the running calls finish.
    """
    results: list = [None] * len(calls)
    with executor(jobs) as pool:
        futures = {pool.submit(fn, *args): i for i, (fn, args) in enumerate(calls)}
        done_count = 0
        error: BaseException | None = None
        pending: set[Future] = set(futures)
        while pending:
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            for f in done:
                done_count += 1
                try:
                    results[futures[f]] = f.result()
                except BaseException as exc:  # noqa: BLE001 - re-raised below
                    error = error or exc
                    for p in pending:
                        p.cancel()
                    continue
                if on_done:
                    on_done(done_count, results[futures[f]])
        if error:
            raise error
    return results
