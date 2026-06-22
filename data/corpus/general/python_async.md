# Python Asyncio

## Definition

Asyncio is Python's library for writing concurrent code using the async and await
syntax. It runs a single-threaded event loop that schedules coroutines
cooperatively.

## How to run a coroutine

- First, define a coroutine with async def.
- Then, await other coroutines inside it.
- Finally, start the event loop with asyncio.run(main()).

## Caveats

- Warning: do not call blocking functions inside the event loop; they stall all
  coroutines.
- Avoid mixing threads and the event loop without run_in_executor.
