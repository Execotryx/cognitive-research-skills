"""BenchCT-style reward evaluation. Transfer protocol messages only, never private stores."""
import argparse
import os
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import benchct as ct
from pinned import check, parse
from receipts import read, send, stable

# Allow a full v2 exclusion set, the signed selection, transport encoding and checkpoint.
CONTROL = 40_000_000
DELIVERY = 335_544_320


def message(path, limit=CONTROL):
    return parse(ct.jobs.file_bytes(path, limit))


def exchange(packet):
    sys.stdout.buffer.write(stable(packet) + b"\n")
    sys.stdout.buffer.flush()
    line = sys.stdin.buffer.readline(CONTROL + 1)
    check(0 < len(line) <= CONTROL and line.endswith(b"\n"), "incomplete reply")
    return parse(line)


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)

    def command(name, *fields):
        a = sub.add_parser(name)
        for field in fields:
            if field == "role":
                a.add_argument(field, choices=ct.ROLES)
            elif field == "challenge":
                a.add_argument(field)
            else:
                a.add_argument(field, type=str if field in ("key", "campaign", "authority", "witness") else Path)
        return a

    command("init", "role", "store")
    a = command("reference", "certs")
    a.add_argument("measurement")
    a.add_argument("guest_policy", type=lambda x: int(x, 0))
    a.add_argument("tcb")
    a.add_argument("version", type=int)
    a = command("configure", "store", "authority", "witness")
    a.add_argument("--history", type=Path)
    a.add_argument("--hardware", type=Path)
    a.add_argument("--reference", type=Path)
    command("enroll", "role", "store", "policy", "key")
    a = command("issue", "store", "campaign")
    a.add_argument("mode", choices=ct.jobs.SIZES)
    a.add_argument("files", nargs="+", type=Path)
    a.add_argument("--arm", choices=("guided", "plain"))
    command("register", "store", "ticket")
    command("witness", "store", "proposal")
    a = command("guest", "policy", "key", "ticket")
    a.add_argument("--root", type=Path, default=Path("."))
    command("release", "store", "campaign", "offer", "before")
    command("append", "store", "dispatch", "notice")
    command("verify", "store", "campaign", "delivery")
    command("report", "store", "campaign")
    command("export", "store", "campaign")
    command("latest", "store", "challenge")
    a = command("audit", "policy", "key", "proof", "latest", "challenge")
    a.add_argument("--ticket", type=Path, required=True, help="independently retained input ticket")
    command("audit-all", "policy", "key", "latest", "challenge").add_argument("proofs", nargs="*", type=Path)
    for action in ("release", "verify", "report", "export", "audit", "audit-all"):
        sub.choices[action].add_argument("--certs", type=Path)
    return p


def run(a):
    action = a.action
    if action == "init":
        return {a.role: ct.initialize(a.store, a.role)}
    if action == "reference":
        return ct.snp.reference(a.certs, a.measurement, a.guest_policy, a.tcb, a.version)
    if action == "configure":
        check(bool(a.hardware) == bool(a.reference), "supply both hardware and engine reference")
        return ct.configure(a.store, a.authority, a.witness, history=a.history,
                            hardware=read(a.hardware) if a.hardware else None, reference=a.reference)
    if action == "enroll":
        return {"policy": ct.enroll(a.store, a.role, read(a.policy), a.key)}
    if action == "guest":
        return ct.guest(read(a.policy), a.key, a.root, read(a.ticket), exchange)
    if action in ("audit", "audit-all"):
        cfg = ct.policy(read(a.policy), a.key)
        current = ct.log.current(cfg, message(a.latest), a.challenge)
        if action == "audit":
            return ct.audit(cfg, message(a.proof), current, a.certs, expected_ticket=read(a.ticket))
        return ct.audit_all(cfg, (message(f) for f in a.proofs), current, a.certs)
    if action in ("register", "append"):
        with ct.store(a.store, "authority") as book:
            if action == "register":
                leaf = ct.input_leaf(book.policy, read(a.ticket))
            else:
                leaf = ct.result_leaf(book.policy, message(a.dispatch)["grant"], read(a.notice))
            return ct.log.append(book, leaf)
    if action in ("witness", "latest"):
        with ct.store(a.store, "witness") as book:
            if action == "witness":
                return ct.log.witness(book, message(a.proposal))
            return ct.log.answer(book, a.challenge)
    with ct.store(a.store, "reviewer") as book:
        if action == "issue":
            return ct.issue(book, a.campaign, a.mode, a.arm, a.files)
        if action == "release":
            return ct.release(book, a.campaign, read(a.offer), message(a.before), a.certs)
        if action == "verify":
            return ct.verify(book, a.campaign, message(a.delivery, DELIVERY), a.certs)
        return ct.report(book, a.campaign, a.certs, export=action == "export")


if __name__ == "__main__":
    os.umask(0o077)
    args = parser().parse_args()
    if args.action == "guest":
        # No diagnostic containing a private input or intermediate result on the host channel.
        try:
            send(run(args))
        except (Exception, KeyboardInterrupt):
            raise SystemExit("Guest stopped without disclosure.") from None
    else:
        send(run(args))
