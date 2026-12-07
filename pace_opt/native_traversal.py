"""Optional packed-array implementation of the ordered traversals."""
import ctypes
from array import array
from itertools import chain
from pathlib import Path

LIBRARY = Path(__file__).with_name("_traverse.so")
try:
    _lib = ctypes.CDLL(str(LIBRARY))
except OSError:
    _lib = None
if _lib is not None:
    _lib.pace_path.argtypes = [ctypes.c_int, *([ctypes.c_void_p] * 7),
                               ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
    _lib.pace_path.restype = ctypes.c_int

available = _lib is not None


def packed(rows):
    offsets = array("i", [0])
    for row in rows:
        offsets.append(offsets[-1] + len(row))
    return offsets, array("i", chain.from_iterable(rows))


def buffer(mask):
    return None if mask is None or not len(mask) else ctypes.addressof(ctypes.c_ubyte.from_buffer(mask))


def path(graph, s, t, block, domain, allowed, weighted):
    offsets, edges, labels_at, owners = graph.packed_traversal
    walk = array("i", [0]) * len(graph.adj)
    count = _lib.pace_path(len(walk), offsets.buffer_info()[0], edges.buffer_info()[0],
                           labels_at.buffer_info()[0], owners.buffer_info()[0],
                           buffer(block), buffer(domain), buffer(allowed),
                           s, t, weighted, walk.buffer_info()[0])
    if count < 0:
        raise MemoryError("BFS scratch allocation")
    return list(reversed(walk[:count])) if count else None
