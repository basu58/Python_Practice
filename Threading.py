# Databricks notebook source
# DBTITLE 1,Threading in Python — In-Depth
# MAGIC %md
# MAGIC # Threading in Python — In-Depth
# MAGIC
# MAGIC A hands-on walkthrough of threads, the GIL, locks, race conditions, queues, and thread pools — every concept has a runnable demo. Practice questions are at the end.

# COMMAND ----------

# DBTITLE 1,1. What Is a Thread?
# MAGIC %md
# MAGIC ## 1. What Is a Thread?
# MAGIC
# MAGIC A **thread** is an independent flow of execution inside a process. All threads in one process share the same memory (variables, objects, file handles), which makes communication cheap — but also dangerous without synchronization.
# MAGIC
# MAGIC **Thread vs Process**
# MAGIC
# MAGIC | | Thread | Process |
# MAGIC |---|---|---|
# MAGIC | Memory | Shared with sibling threads | Isolated |
# MAGIC | Startup cost | Cheap (~µs) | Expensive (~ms) |
# MAGIC | Communication | Direct (shared objects) | Pipes / queues (serialized) |
# MAGIC | One crashes… | Can kill the whole process | Only that process dies |
# MAGIC | Best for | I/O-bound concurrency | CPU-bound parallelism |
# MAGIC
# MAGIC The core module is `threading`.

# COMMAND ----------

# DBTITLE 1,Demo: Creating & Joining Threads
import threading
import time

def worker(name, delay):
    print(f"[{name}] starting")
    time.sleep(delay)          # simulates waiting on I/O
    print(f"[{name}] finished after {delay}s")

# Creating a Thread object does NOT run it yet
t1 = threading.Thread(target=worker, args=("A", 0.5))
t2 = threading.Thread(target=worker, args=("B", 0.2))

t1.start()   # begins running in a new thread
t2.start()

t1.join()    # block the main thread until t1 finishes
t2.join()

print("Main thread: all work done")

# COMMAND ----------

# DBTITLE 1,2. Lifecycle, Daemons & Introspection
# MAGIC %md
# MAGIC ## 2. Lifecycle, Daemons & Introspection
# MAGIC
# MAGIC * `Thread(target=fn, args=..., daemon=...)` — create
# MAGIC * `.start()` — the ONLY correct way to launch (calling `t.run()` executes it in the *current* thread — a classic bug!)
# MAGIC * `.join(timeout=None)` — wait for the thread to finish
# MAGIC * `.is_alive()` — is it still running?
# MAGIC * A **daemon thread** dies automatically when the main thread exits — great for heartbeat/monitor tasks, never for work whose result you need.
# MAGIC * Introspection: `threading.current_thread()`, `threading.active_count()`, `threading.enumerate()`

# COMMAND ----------

# DBTITLE 1,Demo: Daemon Thread
import threading, time

stop = threading.Event()      # the clean way to shut a background thread down

def heartbeat():
    while not stop.is_set():
        time.sleep(0.2)
        print("♥", end="", flush=True)

d = threading.Thread(target=heartbeat, daemon=True)
d.start()

time.sleep(1.0)
stop.set()                    # ask the heartbeat to stop
d.join()                      # wait until it has actually exited
print("\nheartbeat stopped cleanly via Event — no stray prints in later cells.")
print("(Without the stop Event, a daemon thread keeps running until the kernel exits.)")

# COMMAND ----------

# DBTITLE 1,3. Race Conditions & Locks
# MAGIC %md
# MAGIC ## 3. Race Conditions & Locks
# MAGIC
# MAGIC `counter += 1` looks atomic but compiles to **read → add → write**. If a thread is preempted between the read and the write, another thread's update gets overwritten and lost. To make the hazard visible, the demo splits the increment into an explicit **READ → pause → WRITE** so you can watch updates disappear in the output. That unpredictability is the hallmark of a **race condition**.
# MAGIC
# MAGIC Fix: a **`threading.Lock`** — only one thread can hold it at a time. `with lock:` acquires and releases safely, even if an exception is raised inside the block.

# COMMAND ----------

# DBTITLE 1,Demo: Race Condition → Lock Fix
import threading, time

ROUNDS = 1_000
N_THREADS = 4

# --- 1. Broken: read-modify-write with no synchronization ---
counter = 0

def unsafe():
    global counter
    for _ in range(ROUNDS):
        tmp = counter        # READ the shared value...
        time.sleep(0.0001)   # ...other threads run in this gap (the hazard!)...
        counter = tmp + 1    # ...then WRITE back a value that is already stale

ts = [threading.Thread(target=unsafe) for _ in range(N_THREADS)]
for t in ts: t.start()
for t in ts: t.join()
print(f"unsafe → expected {N_THREADS*ROUNDS:,}, got {counter:,}  (updates lost!)")

# --- 2. Fixed: same structure, guarded by a lock ---
counter = 0
lock = threading.Lock()

def safe():
    global counter
    for _ in range(ROUNDS):
        with lock:           # only one thread can be between READ and WRITE
            tmp = counter
            time.sleep(0.0001)
            counter = tmp + 1

ts = [threading.Thread(target=safe) for _ in range(N_THREADS)]
for t in ts: t.start()
for t in ts: t.join()
print(f"locked → expected {N_THREADS*ROUNDS:,}, got {counter:,}")

# COMMAND ----------

# DBTITLE 1,4. The GIL: I/O-bound vs CPU-bound
# MAGIC %md
# MAGIC ## 4. The GIL — When Threads Actually Help
# MAGIC
# MAGIC CPython has a **Global Interpreter Lock**: only one thread executes Python bytecode at any moment.
# MAGIC
# MAGIC * **I/O-bound work** (HTTP calls, DB queries, file/network reads, `time.sleep`): the GIL is *released* while waiting → threads genuinely overlap → near-linear speedup.
# MAGIC * **CPU-bound work** (math loops, parsing, pure-Python number crunching): threads take turns on one core → **no speedup**, sometimes slower than serial. Use `multiprocessing` instead.
# MAGIC * C-implemented libraries (NumPy, pandas, hashlib, zlib) release the GIL during heavy work — threads help there too.
# MAGIC
# MAGIC **Rule of thumb: threads are for waiting, processes are for computing.**

# COMMAND ----------

# DBTITLE 1,Demo: GIL — I/O vs CPU
import threading, time

def io_task():
    time.sleep(0.5)             # simulates waiting on network/disk

# Serial: 4 × 0.5s
start = time.perf_counter()
for _ in range(4):
    io_task()
serial_io = time.perf_counter() - start

# Threaded: overlapping waits
start = time.perf_counter()
ts = [threading.Thread(target=io_task) for _ in range(4)]
for t in ts: t.start()
for t in ts: t.join()
threaded_io = time.perf_counter() - start

print(f"I/O-bound  serial:   {serial_io:.2f}s")
print(f"I/O-bound  threaded: {threaded_io:.2f}s  ← ~4x faster: GIL released while sleeping")

def cpu_task():
    x = sum(i * i for i in range(2_000_000))   # pure-Python CPU work

start = time.perf_counter()
cpu_task(); cpu_task()
serial_cpu = time.perf_counter() - start

start = time.perf_counter()
ts = [threading.Thread(target=cpu_task) for _ in range(2)]
for t in ts: t.start()
for t in ts: t.join()
threaded_cpu = time.perf_counter() - start

print(f"CPU-bound  serial:   {serial_cpu:.2f}s")
print(f"CPU-bound  threaded: {threaded_cpu:.2f}s  ← no faster: GIL serializes the work")

# COMMAND ----------

# DBTITLE 1,5. Thread Communication with Queues
# MAGIC %md
# MAGIC ## 5. Communication Between Threads — `queue.Queue`
# MAGIC
# MAGIC The cleanest way to pass data between threads is a **queue**: it is already thread-safe (all methods use internal locks), bounded queues apply backpressure, and the classic **producer–consumer** pattern falls out naturally.
# MAGIC
# MAGIC * `put()` blocks while the queue is full · `get()` blocks while empty
# MAGIC * End the stream with a **poison pill** — a sentinel like `None` — so consumers know when to stop
# MAGIC
# MAGIC Rule of thumb: **share data via queues, not by poking shared variables.**

# COMMAND ----------

# DBTITLE 1,Demo: Producer–Consumer
import threading, queue, time

q = queue.Queue(maxsize=3)

def producer():
    for i in range(5):
        q.put(i)                    # blocks if the queue is full
        print(f"produced {i}", flush=True)
        time.sleep(0.05)
    q.put(None)                    # poison pill: "no more items"

def consumer():
    while (item := q.get()) is not None:
        time.sleep(0.1)            # simulate slow processing
        print(f"  consumed {item}", flush=True)
    print("consumer saw the poison pill, exiting", flush=True)

p = threading.Thread(target=producer)
c = threading.Thread(target=consumer)
p.start(); c.start()
p.join(); c.join()
print("pipeline finished")

# COMMAND ----------

# DBTITLE 1,6. Thread Pools
# MAGIC %md
# MAGIC ## 6. Thread Pools — `concurrent.futures.ThreadPoolExecutor`
# MAGIC
# MAGIC For "run this function N times concurrently", skip raw threads and use a pool:
# MAGIC
# MAGIC * `submit(fn, ...)` returns a **`Future`**; `future.result()` blocks until done — and re-raises any exception for you
# MAGIC * `map(fn, iterable)` preserves input order in the results
# MAGIC * `max_workers` caps concurrency; the pool **reuses** threads instead of creating one per task
# MAGIC * `as_completed(futures)` yields futures as they finish — perfect for progress reporting

# COMMAND ----------

# DBTITLE 1,Demo: ThreadPoolExecutor
from concurrent.futures import ThreadPoolExecutor, as_completed
import time

def fetch(url_id):
    time.sleep(0.3)                  # simulate an HTTP call
    if url_id == 5:
        raise ValueError("server 5 exploded")
    return f"page-{url_id}: 200 OK"

with ThreadPoolExecutor(max_workers=4) as pool:
    futures = {pool.submit(fetch, i): i for i in range(8)}
    for fut in as_completed(futures):
        try:
            print(fut.result())
        except ValueError as e:
            print(f"task {futures[fut]} failed: {e}")

# COMMAND ----------

# DBTITLE 1,7. Other Primitives & Deadlock
# MAGIC %md
# MAGIC ## 7. Other Synchronization Primitives
# MAGIC
# MAGIC * **`RLock`** — re-entrant lock: the same thread may acquire it repeatedly (needed when locked methods call each other)
# MAGIC * **`Event`** — a one-bit flag: `set()` opens it, `wait()` blocks until open. Perfect for start gates and shutdown signals
# MAGIC * **`Semaphore(n)`** — at most *n* threads inside a section (e.g., cap concurrent downloads)
# MAGIC * **`Condition`** — lock + wait/notify; what `Queue` uses internally
# MAGIC * **`Barrier(n)`** — all *n* threads must arrive before any proceeds
# MAGIC * **`Timer(sec, fn)`** — run a function once after a delay (cancellable)
# MAGIC
# MAGIC **Deadlock** happens when two threads each hold one lock and wait for the other's. Prevention: acquire multiple locks in a **fixed global order**, keep critical sections short, and prefer queues over nested locks.

# COMMAND ----------

# DBTITLE 1,Demo: Event Start Gate
import threading, time

start_gate = threading.Event()
results = []
lock = threading.Lock()

def record(msg):
    with lock:                    # be explicit about shared-list access
        results.append(msg)

def runner(name):
    record(f"{name} ready")
    start_gate.wait()             # block until the gate opens
    record(f"{name} GO!")

runners = [threading.Thread(target=runner, args=(n,)) for n in ("A", "B", "C")]
for r in runners: r.start()

# wait until everyone is ready, then open the gate
while len(results) < 3:
    time.sleep(0.01)
start_gate.set()

for r in runners: r.join()
print("after gate:", [m for m in results if "GO" in m])
print("everyone was ready before anyone went: ready msgs =", sum(1 for m in results if 'ready' in m))

# COMMAND ----------

# DBTITLE 1,8. Cheat Sheet & Best Practices
# MAGIC %md
# MAGIC ## 8. Cheat Sheet
# MAGIC
# MAGIC | Situation | Tool |
# MAGIC |---|---|
# MAGIC | Run a function concurrently | `ThreadPoolExecutor` |
# MAGIC | Protect shared state | `threading.Lock` |
# MAGIC | Pass data between threads | `queue.Queue` |
# MAGIC | Start/stop signal | `threading.Event` |
# MAGIC | Cap concurrency | `Semaphore` or `max_workers=…` |
# MAGIC | CPU-bound parallelism | `multiprocessing` (NOT threads) |
# MAGIC
# MAGIC **Best practices**
# MAGIC 1. Pass data via queues — not by mutating shared variables
# MAGIC 2. Never call `t.run()` — always `t.start()`
# MAGIC 3. Always `join()` threads whose results you need
# MAGIC 4. Keep lock-held sections as short as possible
# MAGIC 5. `daemon=True` only for work you can abandon mid-flight
# MAGIC 6. If you think you need threads, you're probably I/O-bound — verify with a measurement

# COMMAND ----------

# DBTITLE 1,Practice Questions
# MAGIC %md
# MAGIC ---
# MAGIC # 🎯 Practice Questions
# MAGIC
# MAGIC Six exercises below, one cell each. Implement the function/class, **uncomment the asserts**, and run the cell. Read each docstring and hint carefully — several tests check properties (like peak concurrency) that only hold if your solution is genuinely thread-safe.

# COMMAND ----------

# DBTITLE 1,Q1: Thread-Safe Counter
# MAGIC %md
# MAGIC ## Q1: Thread-Safe Counter Class
# MAGIC
# MAGIC **Difficulty:** Easy | **Topic:** Locks
# MAGIC
# MAGIC Build a counter that any number of threads can increment safely.
# MAGIC
# MAGIC *Hint: one `threading.Lock` created in `__init__` is all you need.*

# COMMAND ----------

# DBTITLE 1,Q1 Solution
import threading

class ThreadSafeCounter:
    """A counter that can be incremented safely from many threads."""

    def __init__(self):
        # TODO: create your internal state (count + lock)
        pass

    def increment(self, n=1):
        # TODO: add n to the count safely
        pass

    def value(self):
        # TODO: return the current count
        pass


# --- Test Cases ---
# counter = ThreadSafeCounter()
# def bump():
#     for _ in range(25_000):
#         counter.increment()
# ts = [threading.Thread(target=bump) for _ in range(4)]
# for t in ts: t.start()
# for t in ts: t.join()
# assert counter.value() == 100_000, f"Test 1 Failed: got {counter.value()}"
# assert ThreadSafeCounter().value() == 0, "Test 2 Failed"
# c = ThreadSafeCounter(); c.increment(5); c.increment(2)
# assert c.value() == 7, "Test 3 Failed"
# c.increment(-3)
# assert c.value() == 4, "Test 4 Failed"
# c = ThreadSafeCounter()
# ts = [threading.Thread(target=lambda: c.increment(100)) for _ in range(10)]
# for t in ts: t.start()
# for t in ts: t.join()
# assert c.value() == 1000, "Test 5 Failed"
# print("All Q1 tests passed!")

# COMMAND ----------

# DBTITLE 1,Q2: Parallel Sum
# MAGIC %md
# MAGIC ## Q2: Parallel Sum with a Thread Pool
# MAGIC
# MAGIC **Difficulty:** Easy | **Topic:** ThreadPoolExecutor
# MAGIC
# MAGIC Split the input list into `workers` chunks, sum each chunk in a pooled thread, and return the grand total.
# MAGIC
# MAGIC *Hint: `pool.map(sum, chunks)` runs `sum` on each chunk concurrently and returns results in order.*

# COMMAND ----------

# DBTITLE 1,Q2 Solution
def parallel_sum(nums, workers=4):
    """Split nums into `workers` chunks, sum each chunk in a pooled thread, return the total."""
    # TODO: implement
    pass


# --- Test Cases ---
# assert parallel_sum(list(range(100_000))) == sum(range(100_000)), "Test 1 Failed"
# assert parallel_sum([]) == 0, "Test 2 Failed"
# assert parallel_sum([42]) == 42, "Test 3 Failed"
# assert parallel_sum([-1, 1, -2, 2]) == 0, "Test 4 Failed"
# assert parallel_sum([1.5, 2.5, 3.0]) == 7.0, "Test 5 Failed"
# print("All Q2 tests passed!")

# COMMAND ----------

# DBTITLE 1,Q3: Rate-Limited Runner
# MAGIC %md
# MAGIC ## Q3: Rate-Limited Task Runner
# MAGIC
# MAGIC **Difficulty:** Medium | **Topic:** Pool sizing / Semaphore
# MAGIC
# MAGIC Run a task for every id, but **never more than `limit` at the same time**, and return results in the original order. The provided tracker records the *peak* number of simultaneously running tasks — Test 2 fails if you exceed the cap.
# MAGIC
# MAGIC *Hint: `ThreadPoolExecutor(max_workers=limit)` does the capping for you — or guard the task body with `threading.Semaphore(limit)`.*

# COMMAND ----------

# DBTITLE 1,Q3 Solution
import threading, time
from concurrent.futures import ThreadPoolExecutor

def make_task(task_id, tracker):
    """Returns a task function that tracks how many tasks run at once."""
    def task():
        with tracker["lock"]:
            tracker["running"] += 1
            tracker["peak"] = max(tracker["peak"], tracker["running"])
        time.sleep(0.1)
        with tracker["lock"]:
            tracker["running"] -= 1
        return task_id * 10
    return task

def run_tracker():
    return {"lock": threading.Lock(), "running": 0, "peak": 0}


def run_limited(task_ids, limit, tracker):
    """Run make_task(id, tracker) for every id with at most `limit` concurrent
    executions. Return the results in the same order as task_ids."""
    # TODO: implement
    pass


# --- Test Cases ---
# tr = run_tracker()
# assert run_limited(list(range(10)), 3, tr) == [i * 10 for i in range(10)], "Test 1 Failed"
# assert tr["peak"] <= 3, f"Test 2 Failed: peak concurrency was {tr['peak']}"
# tr = run_tracker()
# assert run_limited([], 2, tr) == [], "Test 3 Failed"
# tr = run_tracker()
# assert run_limited([7], 1, tr) == [70], "Test 4 Failed"
# assert tr["peak"] == 1, "Test 5 Failed"
# print("All Q3 tests passed!")

# COMMAND ----------

# DBTITLE 1,Q4: Producer–Consumer Pipeline
# MAGIC %md
# MAGIC ## Q4: Producer–Consumer Pipeline
# MAGIC
# MAGIC **Difficulty:** Medium | **Topic:** queue.Queue
# MAGIC
# MAGIC Producers push `items` into a queue; consumers pull numbers and square them. Return the consumed values **sorted**. Use `None` as the poison pill — one per consumer.
# MAGIC
# MAGIC *Hint: append squared results to a shared list under a lock; a `queue.Queue` plus poison pills tells every consumer when to stop.*

# COMMAND ----------

# DBTITLE 1,Q4 Solution
def build_pipeline(items, n_consumers=2):
    """Feed items to consumers via a queue; each consumer squares the numbers it gets.
    Return the sorted list of all squared results."""
    # TODO: implement
    pass


# --- Test Cases ---
# assert build_pipeline([1, 2, 3, 4, 5]) == [1, 4, 9, 16, 25], "Test 1 Failed"
# assert build_pipeline([]) == [], "Test 2 Failed"
# assert build_pipeline([3, -3, 3], n_consumers=3) == [9, 9, 9], "Test 3 Failed"
# assert build_pipeline([10]) == [100], "Test 4 Failed"
# assert build_pipeline(list(range(20)), n_consumers=4) == sorted(x * x for x in range(20)), "Test 5 Failed"
# print("All Q4 tests passed!")

# COMMAND ----------

# DBTITLE 1,Q5: Event Start Gate
# MAGIC %md
# MAGIC ## Q5: Synchronized Start with `Event`
# MAGIC
# MAGIC **Difficulty:** Medium | **Topic:** Event
# MAGIC
# MAGIC Spawn one thread per name. Each thread must first record `"<name> ready"`, then **wait on one shared `Event`**, and only then record `"<name> go"`. Return the message list. Test 2 fails if any "go" appears before all "ready" messages.
# MAGIC
# MAGIC *Hint: don't open the gate on a timer — poll (under a lock) until every "ready" is recorded, then `event.set()`.*

# COMMAND ----------

# DBTITLE 1,Q5 Solution
def run_with_start_gate(names, delay=0.1):
    """Each thread appends '<name> ready', waits on ONE shared Event,
    then appends '<name> go'. Return the full list of messages."""
    # TODO: implement
    pass


# --- Test Cases ---
# msgs = run_with_start_gate(["A", "B", "C"])
# assert sorted(msgs) == ["A go", "A ready", "B go", "B ready", "C go", "C ready"], "Test 1 Failed"
# gos = [i for i, m in enumerate(msgs) if m.endswith("go")]
# readys = [i for i, m in enumerate(msgs) if m.endswith("ready")]
# assert max(readys) < min(gos), "Test 2 Failed: someone ran before all were ready"
# assert run_with_start_gate([]) == [], "Test 3 Failed"
# assert run_with_start_gate(["only"]) == ["only ready", "only go"], "Test 4 Failed"
# msgs5 = run_with_start_gate(["X", "Y", "Z", "W"], delay=0.01)
# assert sorted(msgs5) == ["W go", "W ready", "X go", "X ready", "Y go", "Y ready", "Z go", "Z ready"], "Test 5 Failed"
# print("All Q5 tests passed!")

# COMMAND ----------

# DBTITLE 1,Q6: Thread-Safe Cache
# MAGIC %md
# MAGIC ## Q6: Thread-Safe Cache
# MAGIC
# MAGIC **Difficulty:** Medium | **Topic:** Locks + dicts
# MAGIC
# MAGIC Implement a small cache with `put(key, value)` and `get(key, default=None)`. Four writer threads hammer it concurrently while the tests afterwards verify every key landed. One lock guarding the dict is enough.
# MAGIC
# MAGIC *Hint: guard both `put` and `get` with the same lock — reads race with writes too.*

# COMMAND ----------

# DBTITLE 1,Q6 Solution
import threading

class ThreadSafeCache:
    """A dict-like cache safe for concurrent readers and writers."""

    def __init__(self):
        # TODO: set up storage + lock
        pass

    def put(self, key, value):
        # TODO: store value under key
        pass

    def get(self, key, default=None):
        # TODO: return the stored value or the default
        pass


# --- Test Cases ---
# cache = ThreadSafeCache()
# def writer(base):
#     for i in range(100):
#         cache.put(f"k{base}-{i}", base * 1000 + i)
# ws = [threading.Thread(target=writer, args=(w,)) for w in range(4)]
# for t in ws: t.start()
# for t in ws: t.join()
# assert cache.get("k0-0") == 0, "Test 1 Failed"
# assert cache.get("k3-99") == 3999, "Test 2 Failed"
# assert cache.get("missing", "dflt") == "dflt", "Test 3 Failed"
# c = ThreadSafeCache(); c.put("a", 1)
# assert c.get("a") == 1, "Test 4 Failed"
# assert c.get("a", 9) == 1, "Test 5 Failed"
# print("All Q6 tests passed!")