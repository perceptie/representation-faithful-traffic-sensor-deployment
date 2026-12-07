"""Produce a portable release and manifest, retaining every JSON checkpoint (excluding large pickle caches)."""
from pathlib import Path
import hashlib
import os

ROOT=Path(__file__).resolve().parent.parent
def eligible(p):
    if not p.is_file():return False
    name=p.relative_to(ROOT)
    if name.parts[0]=="src":return p.suffix in (".py",".c",".sh")
    if name.parts[0] in {"cache","cells","certified"}:return p.suffix==".json"
    return len(name.parts)==1 and (p.suffix==".json" or p.name=="summary_suite4_detour.md")
def main():
    files=sorted(p for p in ROOT.rglob("*") if eligible(p))
    assert all((ROOT/f).is_file() for f in ("summary_suite4_detour.md","detour_matrix_v4.json","detour_reliability_v4.json","finite_detour_audit_v4.json","host_load.json"))
    (ROOT/"SHA256SUMS").write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(ROOT)}\n" for p in files))
if __name__=="__main__":main()

