"""Combine earlier release exclusion lists and retained observations without reading private keys."""
import argparse
from pathlib import Path
import os
import re
import sqlite3
from contextlib import closing

def collect(ledgers,lists):
    digests=set()
    def add(value):
        if type(value) is not str or not re.fullmatch("[0-9a-f]{64}",value):
            raise ValueError("prior history must contain one lowercase SHA-256 per line")
        digests.add(value)
    for ledger in ledgers:
        if ledger.is_symlink() or not ledger.is_file():
            raise ValueError("supply a regular ledger file")
        with closing(sqlite3.connect(ledger.absolute().as_uri()+"?mode=ro",uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            for (value,) in db.execute("SELECT digest FROM observations"):
                add(value)
    for path in lists:
        if path.is_symlink() or not path.is_file():
            raise ValueError("supply a regular history file")
        for value in path.read_text("ascii").splitlines():
            add(value)
    return sorted(digests)


def export(path,values):
    if not values:
        raise ValueError("no prior observation IDs found, no file written")
    contents="".join(value+"\n" for value in values).encode("ascii")
    if len(contents)>16_000_000:
        raise ValueError("history exceeds the v2 import limit")
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as f:
        f.write(contents)
        f.flush()
        os.fsync(f.fileno())


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ledger",type=Path,action="append",default=[])
    p.add_argument("--history",type=Path,action="append",default=[])
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    values=collect(a.ledger,a.history)
    export(a.out,values)
    print("Exported",len(values),"prior observation IDs")
