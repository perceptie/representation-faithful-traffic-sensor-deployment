"""Compare a rebuilt edition with the frozen artwork. Different TeX installations may change PDF bytes."""
from pathlib import Path
import argparse, hashlib
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('directory',type=Path)
args=ap.parse_args()
ref=Path(__file__).with_name('reference.sha256')
targets={rel:code for code,rel in (row.split('  ',1) for row in ref.read_text().splitlines())}
actual={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in args.directory.iterdir() if f.is_file() and f.suffix in {'.pdf','.png','.tex'}}
diff=sorted(i for i in set(targets)|set(actual) if targets.get(i)!=actual.get(i))
if diff:raise SystemExit('Missing, extra or different: '+', '.join(diff))
print(len(actual),'artwork files match the 12-24 release, byte for byte.')
