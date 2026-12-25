"""Public benchmark city manifest and cohort digest helpers."""
import hashlib
import json


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def cohort_digest(sites) -> str:
    """Preserve full membership and mm-scale offsets independently of JSON float encoding."""
    rows = [(s["host_road"], [(p["road"], round(p["s_m"] * 1000)) for p in s["ports"]]) for s in sites]
    return digest(json.dumps(rows, separators=(",", ":")).encode())
