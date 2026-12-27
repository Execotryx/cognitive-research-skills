"""Witnessed reward evaluation. The guest is the only party accepting a private draw."""
import base64
import math
from contextlib import contextmanager
import os
from pathlib import Path
import secrets
import shutil
import tempfile

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

import assignment as jobs
import benchct_log as log
from benchct_log import open_packet
import benchct_snp as snp
import reviewer
import sandbox_runner as sb
from pinned import HOME, check, parse, sha
from receipts import (Store, bootstrap, equal, identity, packet, prior_history,
                      public, reconstruct, recover, stable, token)

ROLES = ("reviewer", "authority", "witness")
EXTENSION = ("benchct.py", "benchct_log.py", "benchct_snp.py", "benchct_cli.py")


def extension_id():
    return identity({name: sha(HOME / name) for name in EXTENSION})


def initialize(root, role):
    check(role in ROLES, "invalid role")
    key = bootstrap(root, "ct-" + role)
    with Store(root, "ct-" + role) as book:
        book.db.execute("CREATE TABLE checkpoint(id INTEGER PRIMARY KEY CHECK(id=1), value BLOB NOT NULL)")
        book.db.execute("CREATE TABLE enrollment(id INTEGER PRIMARY KEY CHECK(id=1), value BLOB NOT NULL)")
    return key


def policy_check(cfg):
    check(set(cfg) == {"code", "protocol", "runtime", "sandbox", "imported", "reviewer", "witness",
                       "authority", "evaluator", "attestation"} and
          cfg["code"] == jobs.code_id() and cfg["protocol"] == extension_id() and
          cfg["evaluator"] == cfg["authority"], "wrong harness or policy")
    check(len({token(cfg[r]) for r in ROLES}) == 3, "three independent role keys required")
    token(cfg["imported"])
    runtime = cfg["runtime"]
    reviewer.check_policy(cfg, runtime["profile"], identity(runtime))
    if runtime["profile"] == sb.FIXTURE:
        check(equal(cfg["attestation"], snp.TEST), "scripted profile only")
    else:
        check(runtime["profile"] == sb.REAL, "unknown profile")
        snp.validate(cfg["attestation"])


def enrollment(role, cfg):
    return dict(role=role, owner=cfg[role], policy=identity(cfg),
                peer=cfg["authority" if role == "reviewer" else "reviewer"])


def pin(book, role, cfg, prior=()):
    record = enrollment(role, cfg)
    check(book.own == record["owner"] and book.peer is None, "incorrect or enrolled role")
    with book.transaction():
        updated = book.db.execute("UPDATE config SET peer=?,policy=? WHERE peer IS NULL",
                                  (record["peer"], stable(cfg)))
        check(updated.rowcount == 1, "already configured")
        # Only the reviewer retains private exclusions. Other roles pin their commitment.
        if role == "reviewer":
            check(identity(sorted(prior)) == cfg["imported"], "unexpected exclusions")
            book.db.executemany("INSERT INTO observations VALUES(?, 'imported')",
                                ((token(o),) for o in prior))
        receipt = packet(book.key, "ct-enrollment", record)
        book.db.execute("INSERT INTO enrollment VALUES(1,?)", (stable(receipt),))


@contextmanager
def store(root, role):
    with Store(root, "ct-" + role) as book:
        check(role in ROLES and book.policy and book.own == book.policy[role], "unconfigured role")
        policy_check(book.policy)
        row = book.db.execute("SELECT value FROM enrollment WHERE id=1").fetchone()
        record = enrollment(role, book.policy)
        check(row and book.peer == record["peer"] and
              equal(open_packet(parse(row[0]), "ct-enrollment", book.own), record),
              "changed enrollment or role binding")
        yield book


def configure(root, authority, witness, *, history=None, hardware=None, reference=None):
    """Reviewer creates the policy from an independently prepared reference engine."""
    with Store(root, "ct-reviewer") as book:
        check(book.peer is None, "already configured")
        if hardware is None:
            check(reference is None, "hardware evidence required for live work")
            runtime = sb.runtime(sb.FIXTURE, book.root)
            hardware = snp.TEST
        else:
            snp.validate(hardware)
            runtime = sb.runtime(sb.REAL, Path(reference))
        prior = prior_history(history)
        cfg = dict(code=jobs.code_id(), protocol=extension_id(), reviewer=book.own,
                   authority=authority, evaluator=authority, witness=witness, runtime=runtime,
                   sandbox=sb.preflight(book.root), imported=identity(sorted(prior)), attestation=hardware)
        policy_check(cfg)
        if runtime["profile"] == sb.REAL:
            engine = book.root / "engine"
            engine.mkdir(mode=0o700, exist_ok=True)
            shutil.copyfile(Path(reference) / "engine/q35.gguf", engine / "q35.gguf")
            check(sha(engine / "q35.gguf") == sb.MODEL, "reviewer weights changed")
        pin(book, "reviewer", cfg, prior)
        return packet(book.key, "ct-policy", cfg)


def policy(envelope, reviewer_key):
    cfg = open_packet(envelope, "ct-policy", reviewer_key)
    policy_check(cfg)
    check(cfg["reviewer"] == reviewer_key, "wrong reviewer")
    return cfg


def enroll(root, role, envelope, reviewer_key):
    check(role in ("authority", "witness"), "log role required")
    cfg = policy(envelope, reviewer_key)
    with Store(root, "ct-" + role) as book:
        pin(book, role, cfg)
    return identity(cfg)


def box_key(key, peer, grant, direction):
    shared = key.exchange(X25519PublicKey.from_public_bytes(bytes.fromhex(token(peer))))
    context = stable(["reward/benchct/v1", direction, identity(grant)])
    secret = HKDF(algorithm=hashes.SHA256(), length=32, salt=bytes.fromhex(identity(grant)),
                  info=context).derive(shared)
    return AESGCM(secret), context


def seal(data, *args):
    cipher, context = box_key(*args)
    nonce = os.urandom(12)
    return base64.b64encode(nonce + cipher.encrypt(nonce, stable(data), context)).decode("ascii")


def unseal(blob, *args):
    cipher, context = box_key(*args)
    raw = base64.b64decode(blob, validate=True)
    return parse(cipher.decrypt(raw[:12], raw[12:], context))


def ticket_data(cfg, ticket):
    d = open_packet(ticket, "ct-inputs", cfg["reviewer"])
    check(equal(d, dict(policy=identity(cfg), run=token(d["run"]), challenge=token(d["challenge"]),
                        reply=token(d["reply"]))), "invalid enrollment or input commitment")
    return d


def input_leaf(cfg, ticket):
    return dict(kind="inputs", run=ticket_data(cfg, ticket)["run"], digest=identity(ticket))


def issue(book, name, mode, arm, paths):
    # The existing selection transaction marks cases spent even if the session never launches.
    selection = reviewer.select(book, name, mode, arm, paths)
    key = X25519PrivateKey.generate()
    data = dict(policy=identity(book.policy), run=identity(selection), challenge=secrets.token_hex(32),
                reply=public(key))
    ticket = packet(book.key, "ct-inputs", data)
    with book.transaction():
        book.advance(name, "selected", "registered",
                     start=dict(ticket=ticket, private=key.private_bytes_raw().hex()))
    return ticket


def selected(book, row):
    plan, secret, groups = recover(book, row)
    start = parse(row["start"])
    key = X25519PrivateKey.from_private_bytes(bytes.fromhex(token(start["private"])))
    data = ticket_data(book.policy, start["ticket"])
    selection = parse(row["selection"])
    check(data["run"] == identity(selection) and data["reply"] == public(key), "wrong private draw")
    return plan, secret, groups, selection, start["ticket"], key


def verify_offer(cfg, ticket, offer, certs):
    ticket_data(cfg, ticket)
    worker = token(offer["data"]["session"]["worker"])
    data = open_packet(offer, "ct-offer", worker)
    session = data["session"]
    check(set(data) == {"session", "report"} and worker not in {cfg[k] for k in ROLES} and
          equal(session, dict(ticket=identity(ticket), worker=worker, box=token(session["box"]))),
          "incorrect worker or stale session")
    if cfg["runtime"]["profile"] == sb.REAL:
        snp.verify(cfg["attestation"], session, data["report"], certs)
    else:
        check(data["report"] is None and equal(cfg["attestation"], snp.TEST), "fixture evidence only")
    return session


def grant_data(cfg, ticket, offer, before):
    data = ticket_data(cfg, ticket)
    leaves = log.includes(cfg, before, input_leaf(cfg, ticket))
    check(not any(item["kind"] == "result" and item["run"] == data["run"] for item in leaves),
          "input already has a result")
    return dict(run=data["run"], policy=identity(cfg), ticket=identity(ticket), offer=identity(offer),
                worker=offer["data"]["session"]["worker"], checkpoint=identity(before))


def release(book, name, offer, before, certs=None):
    """The only export of reviewer-selected cases is encrypted to the verified guest."""
    cfg = book.policy
    with book.transaction():
        row = book.trial(name, "registered")
        _, secret, _, selection, ticket, key = selected(book, row)
        session = verify_offer(cfg, ticket, offer, certs)
        log.includes(cfg, before, input_leaf(cfg, ticket), log.latest(book))
        grant = packet(book.key, "ct-grant", grant_data(cfg, ticket, offer, before))
        payload = dict(selection=selection, texts=secret["texts"], imported=book.reserved("imported"))
        box = seal(payload, key, session["box"], grant, "jobs")
        book.advance(name, "registered", "launched", permit=grant, approval=offer, acknowledgement=before)
        log.remember(book, before)
    return dict(grant=grant, before=before, box=box)


def result_leaf(cfg, grant, notice):
    g = open_packet(grant, "ct-grant", cfg["reviewer"])
    check(g["policy"] == identity(cfg), "foreign grant")
    data = open_packet(notice, "ct-result-hash", g["worker"])
    check(equal(data, dict(grant=identity(grant), digest=token(data["digest"]))), "wrong result session")
    return dict(kind="result", run=token(g["run"]), digest=data["digest"])


class Draw:
    """The guest can reconstruct this one allocation without access to the reviewer store."""
    def __init__(self, cfg, imported):
        check(type(imported) is list and imported == sorted(set(map(token, imported))) and
              identity(imported) == cfg["imported"], "private history changed")
        self.policy = cfg
        self.imported = imported

    def reserved(self, name):
        check(name == "imported", "unexpected guest history query")
        return self.imported


def execution_check(cfg, root):
    policy_check(cfg)
    check(equal(sb.runtime(cfg["runtime"]["profile"], root), cfg["runtime"]), "engine drift")
    with tempfile.TemporaryDirectory() as d:
        path = Path(d)
        (path / "private.key").write_bytes(os.urandom(32))  # mount-visibility canary
        check(equal(sb.preflight(path), cfg["sandbox"]), "isolation drift")


def binding(cfg, grant, selection):
    return dict(policy=identity(cfg), grant=identity(grant), selection=identity(selection))


def summary(plan, data):
    score = data["score"]
    metric = (dict(edit_reward=score["edit_score"]["reward"]) if plan["mode"] == "edit"
              else dict(numerical_pass=score["passes_checks"]))
    return dict(binding=data["binding"], profile=plan["profile"], mode=plan["mode"], arm=plan["arm"],
                artifacts=identity(plan["artifacts"]), body=identity(data), metric=metric,
                automatic_promotion=False)


def check_claims(claims, profile, tag):
    """Public schema is independent of the guest's summary builder."""
    check(set(claims) == {"binding", "profile", "mode", "arm", "artifacts", "body", "metric",
                          "automatic_promotion"} and equal(claims["binding"], tag)
          and claims["automatic_promotion"] is False and claims["profile"] == profile
          and claims["mode"] in jobs.SIZES, "unexpected certificate fields")
    token(claims["body"])
    token(claims["artifacts"])
    metric = claims["metric"]
    check(type(metric) is dict, "expected a public metric")
    if claims["mode"] == "edit":
        check(claims["arm"] in ("guided", "plain") and set(metric) == {"edit_reward"}
              and type(metric["edit_reward"]) in (int, float)
              and math.isfinite(metric["edit_reward"]), "invalid edit metric")
    else:
        check(claims["arm"] is None and set(metric) == {"numerical_pass"}
              and type(metric["numerical_pass"]) is bool,
              "invalid release metric")


def guest(envelope, reviewer_key, root, ticket, exchange):
    """Single process, single draw. No entry point to sign supplied observations or scores."""
    cfg = policy(envelope, reviewer_key)
    request = ticket_data(cfg, ticket)
    profile = cfg["runtime"]["profile"]
    execution_check(cfg, root)
    signer = Ed25519PrivateKey.generate()
    key = X25519PrivateKey.generate()
    session = dict(ticket=identity(ticket), worker=public(signer), box=public(key))
    report = snp.quote(cfg["attestation"], session) if profile == sb.REAL else None
    offer = packet(signer, "ct-offer", dict(session=session, report=report))
    dispatch = exchange(offer)
    check(type(dispatch) is dict and set(dispatch) == {"grant", "before", "box"}, "dispatch fields")
    grant, before = dispatch["grant"], dispatch["before"]
    g = open_packet(grant, "ct-grant", reviewer_key)
    check(equal(g, grant_data(cfg, ticket, offer, before)), "unapproved dispatch")
    payload = unseal(dispatch["box"], key, request["reply"], grant, "jobs")
    check(type(payload) is dict and set(payload) == {"selection", "texts", "imported"}, "job fields")
    selection = payload["selection"]
    check(identity(selection) == request["run"], "unregistered selection")
    jobs.verify_parent()
    plan, secret, groups = reconstruct(Draw(cfg, payload["imported"]), selection, payload["texts"])
    execution_check(cfg, root)
    tag = binding(cfg, grant, selection)
    decode = jobs.vocabulary(root) if profile == sb.REAL else None
    answers, captures, traces = {}, {}, {}
    # Render locally, with no host-provided job stream, shell command, retry, or tool.
    for stage in (("edit",) if plan["mode"] == "edit" else jobs.gate.ARMS):
        stream, work, index = jobs.work(groups, secret, stage)
        check(jobs.rawhash(stream) == plan["jobs"][stage], "prompt drift")
        raw = sb.run(profile, root, stream, len(work))
        answers[stage], stops = jobs.validate(raw, work, index, profile, decode)
        captures[stage] = packet(signer, "capture", dict(binding=tag, stage=stage,
            input=jobs.rawhash(stream), output=jobs.rawhash(raw), count=len(work), stops=stops))
        traces[stage] = base64.b64encode(raw).decode("ascii")
    score = jobs.score(plan, groups, answers)
    execution_check(cfg, root)
    data = dict(binding=tag, captures=captures, score=score, salt=secrets.token_hex(32))
    cert = packet(signer, "ct-certificate", summary(plan, data))
    notice = packet(signer, "ct-result-hash", dict(grant=identity(grant), digest=identity(cert)))
    after = exchange(notice)
    log.includes(cfg, after, result_leaf(cfg, grant, notice), before)
    # The untrusted relay receives only the reviewer-encrypted opening after the witness.
    return dict(notice=notice, after=after,
                box=seal(dict(certificate=cert, data=data, traces=traces),
                         key, request["reply"], grant, "result"))


def authorized(book, row, certs):
    cfg = book.policy
    plan, secret, groups, selection, ticket, key = selected(book, row)
    offer, grant, before = [parse(row[k]) for k in ("approval", "permit", "acknowledgement")]
    session = verify_offer(cfg, ticket, offer, certs)
    data = open_packet(grant, "ct-grant", book.own)
    check(equal(data, grant_data(cfg, ticket, offer, before)), "dispatch drift")
    return plan, secret, groups, selection, grant, before, key, session


def decide(book, auth, notice, after, cert, data, traces):
    cfg = book.policy
    plan, secret, groups, selection, grant, before, _, session = auth
    leaf = result_leaf(cfg, grant, notice)
    log.includes(cfg, after, leaf, before)
    check(leaf["digest"] == identity(cert), "unlogged certificate")
    claims = open_packet(cert, "ct-certificate", session["worker"])
    profile = cfg["runtime"]["profile"]
    check_claims(claims, profile, binding(cfg, grant, selection))
    check(set(data) == {"binding", "score", "captures", "salt"} and token(data["salt"])
          and equal(data["binding"], claims["binding"]) and claims["mode"] == plan["mode"]
          and claims["arm"] == plan["arm"]
          and claims["body"] == identity(data) and claims["artifacts"] == identity(plan["artifacts"]),
          "certificate fields")
    score = reviewer.rescore(book.root, plan, secret, groups, data, traces, session["worker"])
    check(equal(score, data["score"]), "committed score differs from reviewer calculation")
    live = profile == sb.REAL
    edit = plan["mode"] == "edit"
    expected = ({"edit_reward": score["edit_score"]["reward"]} if edit
                else {"numerical_pass": score["passes_checks"]})
    check(equal(claims["metric"], expected), "public metric differs from reviewer calculation")
    return dict(campaign=plan["campaign"], mode=plan["mode"], arm=plan["arm"], profile=profile,
                attestation=cfg["attestation"]["kind"], witnessed=True,
                inputs=identity(selection), result=identity(cert), checkpoint=identity(after["head"]),
                counts=plan["counts"], analysis=score, independently_rescored=True,
                graded_edit=score["edit_score"] if live and edit else None,
                eligible_for_human_review=live and not edit and score["passes_checks"] is True,
                automatic_promotion=False)


def verify(book, name, delivery, certs=None):
    """Only a successful verification consumes the opening. The launch cannot be repeated."""
    with book.transaction():
        check(type(delivery) is dict and set(delivery) == {"notice", "after", "box"}, "delivery fields")
        row = book.trial(name, "launched")
        auth = authorized(book, row, certs)
        plan, _, _, _, grant, before, key, session = auth
        notice, after = delivery["notice"], delivery["after"]
        leaf = result_leaf(book.policy, grant, notice)
        log.includes(book.policy, after, leaf, before)
        last = log.latest(book)
        check(last is not None, "lost reviewer checkpoint")
        # A concurrent review might have advanced the same history beyond this result.
        short, long = sorted((last, after), key=lambda s: len(s["leaves"]))
        log.extends(short["leaves"], long["leaves"])
        opened = unseal(delivery["box"], key, session["box"], grant, "result")
        check(type(opened) is dict and set(opened) == {"certificate", "data", "traces"}, "opening fields")
        cert, data, blobs = opened["certificate"], opened["data"], opened["traces"]
        check(type(blobs) is dict and set(blobs) == set(plan["jobs"]), "wrong traces")
        traces = {stage: base64.b64decode(value, validate=True) for stage, value in blobs.items()}
        answer = decide(book, auth, notice, after, cert, data, traces)
        for stage, raw in traces.items():
            receipt = data["captures"][stage]
            book.db.execute("INSERT INTO traces VALUES(?,?,?,?)", (name, stage, raw, stable(receipt)))
        log.remember(book, long)
        book.advance(name, "launched", "verified", commitment=dict(notice=notice, after=after),
                     outcome=dict(certificate=cert, data=data))
    return answer


def report(book, name, certs=None, *, export=False):
    with book.transaction():
        row = book.trial(name, "verified")
        auth = authorized(book, row, certs)
        receipt, saved = parse(row["commitment"]), parse(row["outcome"])
        check(set(receipt) == {"notice", "after"} and set(saved) == {"certificate", "data"},
              "unexpected retained fields")
        last = log.latest(book)
        check(last is not None, "lost reviewer checkpoint")
        log.extends(receipt["after"]["leaves"], last["leaves"])
        traces = {}
        for record in book.db.execute("SELECT * FROM traces WHERE campaign=?", (name,)):
            stage = record["stage"]
            check(equal(parse(record["receipt"]), saved["data"]["captures"][stage]), "receipt drift")
            traces[stage] = record["body"]
        answer = decide(book, auth, receipt["notice"], receipt["after"], saved["certificate"],
                        saved["data"], traces)
        if not export:
            return answer
        proof = dict(ticket=parse(row["start"])["ticket"], offer=parse(row["approval"]),
                     grant=auth[4], before=auth[5], certificate=saved["certificate"],
                     notice=receipt["notice"], after=receipt["after"])
        return packet(book.key, "ct-verified", proof)


def _opening(cfg, evidence, leaves, certs, expected_ticket=None):
    """Verify one opening against the already authenticated latest history."""
    proof = open_packet(evidence, "ct-verified", cfg["reviewer"])
    check(set(proof) == {"ticket", "offer", "grant", "before", "notice", "after", "certificate"},
          "unexpected proof fields")
    ticket, offer, grant, before, notice, after, cert = [
        proof[k] for k in ("ticket", "offer", "grant", "before", "notice", "after", "certificate")]
    if expected_ticket is not None:
        check(equal(ticket, expected_ticket), "certificate for a different ticket")
    session = verify_offer(cfg, ticket, offer, certs)
    data = open_packet(grant, "ct-grant", cfg["reviewer"])
    check(equal(data, grant_data(cfg, ticket, offer, before)), "audit authorization")
    leaf = result_leaf(cfg, grant, notice)
    log.extends(log.includes(cfg, after, leaf, before), leaves)
    claims = open_packet(cert, "ct-certificate", session["worker"])
    check(identity(cert) == leaf["digest"], "audit certificate")
    check_claims(claims, cfg["runtime"]["profile"],
                 dict(policy=identity(cfg), grant=identity(grant), selection=data["run"]))
    return dict(result=leaf["digest"], inputs=leaf["run"], attestation=cfg["attestation"]["kind"],
                profile=claims["profile"], mode=claims["mode"], arm=claims["arm"],
                artifacts=token(claims["artifacts"]),
                metric=claims["metric"], reviewer_signed=True, witnessed=True,
                private_trace_checked_by_auditor=False, automatic_promotion=False)


def audit(cfg, evidence, current, certs=None, *, expected_ticket=None):
    """The auditor supplies a registered ticket independently of the result sender."""
    check(expected_ticket is not None, "original ticket required for a single audit")
    policy_check(cfg)
    ticket_data(cfg, expected_ticket)
    return _opening(cfg, evidence, log.inspect(cfg, current), certs, expected_ticket)


def audit_all(cfg, proofs, current, certs=None):
    """Require one opening per logged result. Input-only reservations have no result to check."""
    policy_check(cfg)
    leaves = log.inspect(cfg, current)
    expected = {item["run"]: item["digest"] for item in leaves if item["kind"] == "result"}
    check(expected, "no logged results to audit")
    count = len(expected)
    for proof in proofs:
        check(expected, "extra result certificate")
        result = _opening(cfg, proof, leaves, certs)
        check(expected.pop(result["inputs"], None) == result["result"], "unmatched result certificate")
    check(not expected, "missing result certificate")
    return dict(checked_results=count, checkpoint=identity(current["head"]),
                all_logged_results_verified=True, automatic_promotion=False)
