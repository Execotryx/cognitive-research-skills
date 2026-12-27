"""Small offline transparency log. A complete prefix is the inclusion and consistency proof."""
import hashlib
import re
import time

from pinned import check, parse
from receipts import equal, identity, open_packet as verify_packet, packet, stable, token

LIMIT = 16_384


def open_packet(envelope, purpose, pub):
    """IDs cover the serialized envelope. Accept exactly the sender's signature encoding."""
    check(type(envelope) is dict and type(envelope.get("signature")) is str and
          re.fullmatch("[0-9a-f]{128}", envelope["signature"]), "noncanonical signature encoding")
    return verify_packet(envelope, purpose, pub)


def root(entries):
    """RFC 9162 section 2.1, with canonical JSON leaves and SHA-256."""
    def tree(start, n):
        if not n:
            return hashlib.sha256(b"").digest()
        if n == 1:
            return hashlib.sha256(b"\x00" + stable(entries[start])).digest()
        left = 1 << ((n - 1).bit_length() - 1)
        return hashlib.sha256(b"\x01" + tree(start, left) + tree(start + left, n - left)).digest()
    return tree(0, len(entries)).hex()


def header(policy, leaves):
    return dict(log=identity(policy), size=len(leaves), root=root(leaves))


def inspect(policy, snapshot, *, witnessed=True):
    """Verify all leaves, the authority root and (normally) the independent countersignature."""
    fields = {"leaves", "head"} | ({"seal"} if witnessed else set())
    check(type(snapshot) is dict and set(snapshot) == fields, "checkpoint fields")
    leaves = snapshot["leaves"]
    check(type(leaves) is list and 0 < len(leaves) <= LIMIT, "checkpoint length")
    seen = set()
    inputs = 0
    for item in leaves:
        check(type(item) is dict and set(item) == {"kind", "run", "digest"}, "leaf fields")
        kind, run = item["kind"], token(item["run"])
        token(item["digest"])
        check(kind in ("inputs", "result") and (kind, run) not in seen and
              (kind == "inputs" or ("inputs", run) in seen), "unexpected or repeated leaf")
        seen.add((kind, run))
        if kind == "inputs":
            inputs += 1
    # A pending draw must still be able to append its result if all other draws finish first.
    check(2 * inputs <= LIMIT, "insufficient result capacity")
    head = open_packet(snapshot["head"], "ct-head", policy["authority"])
    check(equal(head, header(policy, leaves)), "incorrect log root or size")
    if witnessed:
        seal = open_packet(snapshot["seal"], "ct-checkpoint", policy["witness"])
        check(type(seal.get("time_ns")) is int and seal["time_ns"] > 0 and
              equal(seal, dict(head=identity(snapshot["head"]), time_ns=seal["time_ns"])),
              "wrong witnessed checkpoint")
    return leaves


def extends(old, new):
    check(len(old) <= len(new) and old == new[:len(old)], "log rollback or fork")


def includes(policy, checkpoint, leaf, previous=None):
    leaves = inspect(policy, checkpoint)
    if previous is not None:
        extends(inspect(policy, previous), leaves)
    check(leaf in leaves, "missing log inclusion")
    return leaves


def latest(book, *, witnessed=True):
    row = book.db.execute("SELECT value FROM checkpoint WHERE id=1").fetchone()
    if row is None:
        check(not book.db.execute("SELECT 1 FROM events WHERE status='ct-head'").fetchone(),
              "missing retained checkpoint")
        return None
    snapshot = parse(row[0])
    inspect(book.policy, snapshot, witnessed=witnessed)
    event = book.db.execute("SELECT ref FROM events WHERE status='ct-head' ORDER BY seq DESC LIMIT 1").fetchone()
    check(event and event[0] == identity(snapshot), "retained checkpoint drift")
    return snapshot


def remember(book, snapshot):
    check(book.db.in_transaction, "atomic checkpoint required")
    book.db.execute("INSERT OR REPLACE INTO checkpoint VALUES(1,?)", (stable(snapshot),))
    book.log(None, "ct-head", snapshot)


def append(authority, leaf):
    check(authority.own == authority.policy["authority"], "wrong authority")
    with authority.transaction():
        prior = latest(authority, witnessed=False)
        leaves = prior["leaves"] if prior else []
        if leaf in leaves:
            return prior
        leaves = leaves + [leaf]
        snap = dict(leaves=leaves, head=packet(authority.key, "ct-head", header(authority.policy, leaves)))
        inspect(authority.policy, snap, witnessed=False)
        remember(authority, snap)
        return snap


def witness(book, proposal):
    check(book.own == book.policy["witness"], "wrong witness")
    leaves = inspect(book.policy, proposal, witnessed=False)
    with book.transaction():
        prior = latest(book)
        if prior:
            extends(prior["leaves"], leaves)
            if equal(prior["head"], proposal["head"]):
                return prior
        seal = packet(book.key, "ct-checkpoint",
                      dict(head=identity(proposal["head"]), time_ns=time.time_ns()))
        snap = dict(proposal, seal=seal)
        remember(book, snap)
    return snap


def answer(book, challenge):
    """Reply to an auditor's independent nonce so an old checkpoint cannot be substituted."""
    check(book.own == book.policy["witness"], "wrong witness")
    with book.transaction():
        snapshot = latest(book)
        check(snapshot is not None, "empty log")
        return packet(book.key, "ct-current", dict(challenge=token(challenge), checkpoint=snapshot))


def current(policy, reply, challenge):
    data = open_packet(reply, "ct-current", policy["witness"])
    check(set(data) == {"challenge", "checkpoint"} and data["challenge"] == token(challenge),
          "stale witness reply")
    inspect(policy, data["checkpoint"])
    return data["checkpoint"]
