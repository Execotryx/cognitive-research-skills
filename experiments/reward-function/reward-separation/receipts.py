"""Private state and typed receipts for two separately administered offline roles."""
import os
from pathlib import Path
import re
import sqlite3
import time
from contextlib import contextmanager
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.exceptions import InvalidSignature
from pinned import parse, check
from assignment import stable, file_bytes, identity

DOMAIN = b"reward-separation/reviewer/v2\0"
HEX = re.compile(r"[0-9a-f]{64}")
LABEL = re.compile(r"[a-z0-9][a-z0-9_.-]{0,79}")


def equal(a,b):
    return stable(a) == stable(b)


def token(value):
    check(type(value) is str and HEX.fullmatch(value), "invalid digest")
    return value


def label(value):
    check(type(value) is str and LABEL.fullmatch(value), "campaign must be lower-case ASCII")
    return value


def read(path):
    return parse(file_bytes(path, 4_000_000).decode("utf8"))


def send(data):
    print(stable(data).decode("ascii"))


def public(key):
    return key.public_key().public_bytes_raw().hex()


def packet(key, purpose, data):
    message = [purpose, data]
    sig = key.sign(DOMAIN + stable(message)).hex()
    return dict(purpose=purpose, data=data, signature=sig)


def open_packet(envelope, purpose, pub):
    check(type(envelope) is dict and set(envelope) == {"purpose","data","signature"}
          and envelope["purpose"] == purpose and type(envelope["data"]) is dict,
          "incorrect receipt type")
    key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(token(pub)))
    try:
        key.verify(bytes.fromhex(envelope["signature"]), DOMAIN + stable([purpose,envelope["data"]]))
    except (InvalidSignature, TypeError, ValueError) as exc:
        raise ValueError("unapproved signer or altered record") from exc
    return envelope["data"]


SCHEMA = """
PRAGMA user_version=2;
CREATE TABLE config(role TEXT PRIMARY KEY, own TEXT NOT NULL, peer TEXT, policy BLOB);
CREATE TABLE trials(campaign TEXT PRIMARY KEY, status TEXT NOT NULL, selection BLOB NOT NULL,
    secret BLOB NOT NULL, proposal BLOB, approval BLOB, start BLOB, permit BLOB, commitment BLOB, acknowledgement BLOB, outcome BLOB);
CREATE TABLE observations(digest TEXT PRIMARY KEY, campaign TEXT NOT NULL);
CREATE TABLE traces(campaign TEXT, stage TEXT, body BLOB NOT NULL, receipt BLOB NOT NULL,
    PRIMARY KEY(campaign,stage));
CREATE TABLE reviews(campaign TEXT PRIMARY KEY, status TEXT, summary BLOB);
CREATE TABLE events(seq INTEGER PRIMARY KEY, t INTEGER NOT NULL, campaign TEXT,
    status TEXT NOT NULL, ref TEXT NOT NULL);
"""


def bootstrap(root, role):
    root = Path(root)
    root.mkdir(mode=0o700,parents=False,exist_ok=False)
    check(root.resolve() == root.absolute(), "use canonical state path")
    key = Ed25519PrivateKey.generate()
    fd = os.open(root/"private.key", os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600)
    with os.fdopen(fd,"wb") as stream:
        stream.write(key.private_bytes_raw())
        stream.flush()
        os.fsync(stream.fileno())
    path = root/"ledger.sqlite"
    path.touch(mode=0o600,exist_ok=False)
    db = sqlite3.connect(path)
    try:
        db.executescript(SCHEMA)
        with db:
            db.execute("INSERT INTO config(role,own) VALUES(?,?)",(role,public(key)))
    finally:
        db.close()
    return public(key)


class Store:
    def __init__(self, path, role):
        self.root = Path(path).absolute()
        check(self.root.resolve() == self.root, "no symlinks in store path")
        for p in (self.root,self.root/"private.key",self.root/"ledger.sqlite"):
            st = p.lstat()
            check(st.st_uid == os.geteuid() and st.st_mode & 0o077 == 0 and
                  not p.is_symlink() and (p.is_dir() if p==self.root else
                  p.is_file() and st.st_nlink==1), "private files and owner-only permissions required")
        self.key = Ed25519PrivateKey.from_private_bytes(file_bytes(self.root/"private.key",32))
        self.own = public(self.key)
        uri = (self.root/"ledger.sqlite").as_uri()+"?mode=rw"
        self.db = sqlite3.connect(uri, uri=True, timeout=30, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("PRAGMA trusted_schema=OFF")
        if self.db.execute("PRAGMA user_version").fetchone()[0] != 2:
            self.db.close()
            raise ValueError("reviewer selection requires new v2 stores and migrated history")
        rows = self.db.execute("SELECT * FROM config").fetchall()
        check(len(rows)==1 and rows[0]["own"]==self.own and rows[0]["role"]==role, "wrong ledger")
        self.peer = rows[0]["peer"]
        self.policy = parse(rows[0]["policy"]) if rows[0]["policy"] else None

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    @contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def pin(self, peer, config, prior=()):
        check(token(peer)!=self.own, "roles require distinct keys")
        with self.transaction():
            changed = self.db.execute("UPDATE config SET peer=?,policy=? WHERE peer IS NULL",
                                      (peer,stable(config)))
            check(changed.rowcount==1, "already enrolled")
            check(config["imported"]==identity(sorted(prior)), "different prior exclusions")
            self.db.executemany("INSERT INTO observations VALUES(?, 'imported')",
                                ((token(x),) for x in prior))
        self.peer,self.policy = peer,config

    def log(self, name, status, data):
        self.db.execute("INSERT INTO events(t,campaign,status,ref) VALUES(?,?,?,?)",
                        (time.time_ns(),name,status,identity(data)))

    def allocate(self, selection, secret, proposal=None):
        check(self.db.in_transaction, "atomic allocation required")
        p = selection["data"]["plan"]
        name = label(p["campaign"])
        check(name != "imported", "reserved campaign label")
        status = "reserved" if proposal else "selected"
        try:
            self.db.execute("INSERT INTO trials(campaign,status,selection,secret,proposal) "
                            "VALUES(?,?,?,?,?)",(name,status,stable(selection),stable(secret),
                                                stable(proposal) if proposal else None))
            self.db.executemany("INSERT INTO observations VALUES(?,?)",
                                ((token(o),name) for o in p["observations"]))
        except sqlite3.IntegrityError as exc:
            raise ValueError("campaign or observation already consumed") from exc
        self.log(name,status,proposal or selection)

    def reserved(self, name):
        return sorted(r[0] for r in self.db.execute(
            "SELECT digest FROM observations WHERE campaign=?",(name,)))

    def trial(self, name, *expected):
        row = self.db.execute("SELECT * FROM trials WHERE campaign=?", (label(name),)).fetchone()
        check(row is not None and (not expected or row["status"] in expected), "unknown or spent trial")
        return row

    def advance(self, name, before, after, **fields):
        check(self.db.in_transaction and set(fields) <= {"proposal","approval","start","permit","commitment","acknowledgement","outcome"},
              "invalid transition")
        updates = ["status=?"] + [k+"=?" for k in fields]
        result = self.db.execute("UPDATE trials SET "+",".join(updates)+" WHERE campaign=? AND status=?",
                                 (after, *(stable(v) for v in fields.values()),name,before))
        check(result.rowcount==1, "trial already claimed")
        self.log(name,after,fields)

    def history(self):
        return [dict(row) for row in self.db.execute("SELECT * FROM events ORDER BY seq")]


def binding(proposal, approval, permit=None):
    p = proposal["data"]
    return dict(campaign=p["campaign"], proposal=identity(proposal), grant=identity(approval),
                challenge=approval["data"]["challenge"], dispatch=identity(permit) if permit else None)


def check_result(pub, outcome, proposal, approval, commitment, permit):
    result = open_packet(outcome,"outcome",pub)
    ticket = open_packet(commitment,"commitment",pub)
    name = binding(proposal, approval, permit)
    check(equal(ticket, dict(**name, outcome=identity(outcome))),
          "result differs from recorded commitment")
    check(equal(result.get("binding"),name) and result.get("automatic_promotion") is False
          and result.get("status") in ("completed","aborted"), "unbound verdict")
    p = proposal["data"]
    check(result.get("mode")==p["mode"] and result.get("profile")==p["profile"], "role mismatch")
    fields = {"binding","mode","profile","status","automatic_promotion","salt"}
    token(result["salt"])
    check(set(result)==fields | ({"captures","score"} if result["status"]=="completed" else set()),
          "unexpected outcome fields")
    if result["status"]=="completed":
        check(permit is not None, "no witness for this launch")
        check(type(result["captures"]) is dict and set(result["captures"]) == set(p["jobs"]),
              "missing arm or invalid capture map")
        check(type(result["score"]) is dict, "invalid score map")
        for stage, record in result["captures"].items():
            proof = open_packet(record, "capture", pub)
            check(type(proof.get("stops")) is dict and
                  all(type(n) is int and n>0 for n in proof["stops"].values()) and
                  type(proof.get("count")) is int and
                  equal(proof["binding"],name) and proof["stage"]==stage and
                  proof["input"]==p["jobs"][stage] and proof["count"]==p["counts"][stage]
                  and sum(proof["stops"].values())==proof["count"], "capture pairing")
            token(proof["output"])
    return result

def prior_history(path):
    if path is None:
        return set()
    return {token(line) for line in file_bytes(path, 16_000_000).decode("ascii").splitlines()}


def base_exclusions(book):
    from pinned import HOME
    prior=book.reserved("imported")
    check(identity(prior)==book.policy["imported"],"imported history drift")
    return set(prior) | set(parse((HOME/"evidence/spent.json").read_bytes())["observations"])


def reconstruct(book, selection, texts):
    """Both roles render the complete plan locally. Only the reviewer supplies randomness."""
    import assignment as jobs
    check(book.policy is not None and jobs.code_id()==book.policy["code"],"unapproved harness")
    data=open_packet(selection,"selection",book.policy["reviewer"])
    check(set(data)=={"plan","seed","previous"}, "selection fields")
    plan=data["plan"]
    mode=plan["mode"]
    previous=data["previous"]
    check(isinstance(previous,list) and previous==sorted(set(map(token,previous)))
          and (mode!="edit" or not previous),"invalid exclusion history")
    excluded=sorted(base_exclusions(book).union(previous)) if mode!="edit" else []
    secret=dict(campaign=label(plan["campaign"]),mode=mode,arm=plan["arm"],
                seed=token(data["seed"]),nonce=token(plan["nonce"]),texts=texts,excluded=excluded)
    check(jobs.pins(texts)==plan["artifacts"] and identity(secret)==plan["reservation"],
          "artifacts or selection changed")
    groups,obs=jobs.build(secret["seed"],excluded,mode,secret["arm"])
    check(equal(jobs.describe(secret,groups,obs,book.policy),plan),"jobs or scoring policy drift")
    return plan,secret,groups


def recover(book,row):
    plan,secret,groups=reconstruct(book,parse(row["selection"]),parse(row["secret"])["texts"])
    check(equal(secret,parse(row["secret"])) and plan["campaign"]==row["campaign"] and
          book.reserved(row["campaign"])==plan["observations"], "reserved selection drift")
    if row["proposal"] is not None:
        proposal=open_packet(parse(row["proposal"]),"proposal",book.policy["evaluator"])
        check(equal(proposal,plan),"proposal differs from reviewer draw")
    return plan,secret,groups
