"""Per-run thread and worker budget guards for shared Linux compute hosts."""
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic, sleep

MAX_WORKERS = 4
THREAD_ENV = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS")
for name in THREAD_ENV:
    os.environ[name] = "1"


def _account_thread_ticks():
    ticks = {}
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit() or int(proc.name) == os.getpid():
            continue
        try:
            if proc.stat().st_uid != os.getuid():
                continue
            for thread in (proc / "task").iterdir():
                try:
                    fields = (thread / "stat").read_text().rpartition(") ")[2].split()
                    ticks[thread.name] = int(fields[11]) + int(fields[12])
                except (FileNotFoundError, ProcessLookupError, PermissionError):
                    continue
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
    return ticks


def worker_budget(requested, snapshot=None):
    if not 1 <= requested <= MAX_WORKERS:
        raise ValueError(f"workers must be between 1 and {MAX_WORKERS}")
    if sys.platform != "linux":
        return requested
    import pwd
    account = os.environ.get("PACE_GUARD_ACCOUNT")
    if not account or pwd.getpwuid(os.getuid()).pw_name != account:
        return requested
    start = monotonic()
    before = _account_thread_ticks()
    sleep(0.8)
    after = _account_thread_ticks()
    interval = monotonic() - start
    raw = subprocess.check_output(["ps", "-u", account, "-L", "-o", "lwp=,stat="], text=True)
    states = dict(line.split() for line in raw.splitlines())
    runnable = {tid for tid, state in states.items() if state.startswith("R")}
    cpu = {tid for tid, ticks in after.items() if tid in states and
           ticks - before.get(tid, 0) > .05 * interval * os.sysconf("SC_CLK_TCK")}
    active = len(runnable | cpu)
    if snapshot is not None:
        snapshot.update(utc=datetime.now(timezone.utc).isoformat(), total_lwp=len(states),
                        runnable=len(runnable), sampled_cpu_gt_5pct=len(cpu), active_union=active,
                        interval_s=interval)
    # Reserve room for the driver and CBC's controlling thread per worker.
    available = (40 - active - 1) // 2
    if available <= 0:
        raise SystemExit(f"{account} has {active} active CPU threads; no PACE workers launched")
    actual = min(requested, available)
    print(f"{account}: total LWPs={len(states)}, runnable={len(runnable)}, "
          f"CPU>5%={len(cpu)}, active union={active}, PACE workers={actual}", flush=True)
    return actual
