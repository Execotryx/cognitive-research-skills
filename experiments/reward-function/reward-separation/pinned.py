"""Read the pinned offline studies without changing their code or data."""
from pathlib import Path
import tempfile, hashlib, sys, json, zipfile

HOME = Path(__file__).resolve().parent
SRC = HOME / "source"
HISTORICAL = "4f9cb69e6afbe32fcb7e08dc219686d049028ac6c7291af2dc7d580f5b7c12ff"
RESULT = "be90f7a81b9939dee2ec58a697a5568917f8668ae90c05d381c1f7c46053c4ab"
V2 = "2f59121285bb3b8915c6679e5c281c3ee94dc1c106b158b9c40bdd64bfab95aa"
def check(ok,why):
    if not ok:
        raise ValueError(why)
def sha(file):
    with open(file,"rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()
def digest(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()
def dump(obj):
    return json.dumps(obj,separators=(",",":"),ensure_ascii=True,allow_nan=False)
def lines(rows):
    return "".join(dump(x)+"\n" for x in rows)
def no_duplicates(pairs):
    data=dict(pairs)
    check(len(data)==len(pairs),"repeated key")
    return data
def parse(s):
    def invalid(_):
        raise ValueError("nonfinite")
    return json.loads(s,object_pairs_hook=no_duplicates,parse_constant=invalid)
def newfile(p, text):
    with p.open("xb") as f:
        f.write(text.encode())
check(sha(SRC/"field-audit.zip")==HISTORICAL and sha(SRC/"public_result.py")==RESULT,"changed source")
_tmp=tempfile.TemporaryDirectory()
with zipfile.ZipFile(SRC/"field-audit.zip") as z:
    z.extractall(_tmp.name)
AUDIT=Path(_tmp.name)/"field-audit"
sys.path.insert(0,str(AUDIT))
import bridge
from frozen import (BANK, VIEWS, ORDERS, STATES, saved, v2, cases, bench, lr, public, task, obs,
                    make, ans, canonical, verify_parent, _token, solver)
import panels, release_cli, decision
from design import ARMS as ALTERNATES, ADDED
from proposal import propose, render
from pathlib import Path as _Path
check(sha(_Path(v2.__file__))==V2,"strict v2 changed")
RELEASE=AUDIT/"regression-study"/"release-tests"
ORIGINAL=next(RELEASE.rglob("verify_tokens.py")).parent
from functools import lru_cache
@lru_cache(maxsize=1)
def spent():
    t=parse((RELEASE/"study"/"spent.json").read_text())
    return frozenset(set(t["observations"]) | set(t["excluded"]) | set(panels.exclude()) |
        panels.test_observations(panels.suite("sizing preview",mode="skill")))
def fresh(seed,exclude=()):
    seen=spent() | set(exclude)
    groups=panels.suite(seed,mode="skill",seen_extra=seen)
    ids=panels.test_observations(groups)
    check(len(ids)==192 and not ids&seen and len(groups)==251,"panel overlap or missing cases")
    return groups
