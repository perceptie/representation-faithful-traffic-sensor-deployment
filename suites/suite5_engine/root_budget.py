"""Wall-clock guard for the short root phase, including CBC and native pricing."""
import os
import signal
import traceback
from itertools import islice
from multiprocessing import Pipe
from time import monotonic


def budget_root(price, rows, stats, keys, deadline, bounded):
    last_values = None
    if not bounded:
        def remember(values):
            nonlocal last_values
            if values is not None:
                last_values = values
        price(remember)
        return last_values

    rx, tx = Pipe(duplex=False)
    pid = os.fork()
    if pid == 0:
        rx.close()
        try:
            os.setsid()
            sent = len(rows)

            def snapshot(values):
                nonlocal sent
                new_rows = list(islice(rows, sent, None))
                tx.send(('state', {k: stats[k] for k in keys if k in stats}, new_rows, values))
                sent = len(rows)

            price(snapshot)
            tx.send(('done',))
            os._exit(0)
        except BaseException:
            tx.send(('error', traceback.format_exc()))
            os._exit(1)
    tx.close()
    done = False
    try:
        while (left := deadline - monotonic()) > 0 and rx.poll(left):
            message = rx.recv()
            if message[0] == 'done':
                done = True
                break
            if message[0] == 'error':
                # The child exits immediately after this message. Reap it like
                # a completed process and preserve its traceback. A group kill
                # could race with exit and mask the error as a timeout.
                done = True
                raise RuntimeError(message[1])
            _, state, new_rows, values = message
            stats.update(state)
            rows.update(dict.fromkeys(new_rows))
            if values is not None:
                last_values = values
    finally:
        if not done:
            stats['gate'] = 'time'
            try:
                os.killpg(pid, signal.SIGKILL)
            except ProcessLookupError:
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
        _, status = os.waitpid(pid, 0)
        rx.close()
    if done and os.waitstatus_to_exitcode(status) != 0:
        raise RuntimeError('Root LP child failed')
    return last_values

