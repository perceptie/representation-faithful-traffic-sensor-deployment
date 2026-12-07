import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SUITE = HERE.parent
OUT = SUITE
CASES = SUITE / 'cases'
FROZEN = SUITE.parent / 'base'
PROBE = FROZEN / 'shared_modules/polyhedral'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write(path, data):
    tmp = path.with_suffix('.part')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, allow_nan=False) + '\n')
    tmp.replace(path)

