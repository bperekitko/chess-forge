import asyncio
from collections.abc import Callable
from contextlib import suppress


async def disk[T](function: Callable[[], T]) -> T:
    # Let staging or an admitted SQLite transaction finish before cancellation cleans it up.
    worker = asyncio.create_task(asyncio.to_thread(function))
    try:
        return await asyncio.shield(worker)
    except asyncio.CancelledError:
        with suppress(Exception):
            await worker
        raise
