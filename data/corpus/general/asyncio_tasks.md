# Asyncio Tasks and Concurrency

## Definition

A task in asyncio is a wrapper around a coroutine that schedules it to run
concurrently on the event loop.

## How to run concurrent work

- First, create tasks with asyncio.create_task to start them running.
- Then, await asyncio.gather to wait for several tasks together.
- Finally, set timeouts and cancellation to bound how long work may run.

## Caveats

- Caution: do not call blocking functions inside a coroutine; they stall the loop.
- Avoid forgetting to await a task, or its exceptions are silently swallowed.

## Evidence

- Benchmarks show asyncio handles tens of thousands of concurrent I/O-bound
  connections on a single thread.
