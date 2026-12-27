"""BenchCT controls. Only isolated fixtures run here. Hardware tests use synthetic fields."""
from contextlib import ExitStack
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import benchct as ct
from benchct import log, snp
from pinned import parse
from receipts import identity, packet, stable


class Protocol(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.file = self.root / "editor"
        self.file.write_text("fixture:correct")
        self.rk, self.ak, self.wk = [ct.initialize(self.root / role, role) for role in ct.ROLES]
        self.env = ct.configure(self.root / "reviewer", self.ak, self.wk)
        for role in ct.ROLES[1:]:
            ct.enroll(self.root / role, role, self.env, self.rk)
        self.r, self.a, self.w = [stack.enter_context(ct.store(self.root / role, role)) for role in ct.ROLES]
        self.cfg = self.r.policy

    def begin(self, name="demo"):
        self.name = name
        self.ticket = ct.issue(self.r, name, "edit", "guided", [self.file])
        self.leaf = ct.input_leaf(self.cfg, self.ticket)
        self.head = log.append(self.a, self.leaf)
        self.before = log.witness(self.w, self.head)

    def transfer(self, message):
        if message["purpose"] == "ct-offer":
            self.offer = message
            self.dispatch = ct.release(self.r, self.name, message, self.before)
            return self.dispatch
        self.assertEqual(message["purpose"], "ct-result-hash")
        self.assertEqual(set(message["data"]), {"digest", "grant"})
        self.notice = message
        self.result = ct.result_leaf(self.cfg, self.dispatch["grant"], message)
        self.proposal = log.append(self.a, self.result)
        self.after = log.witness(self.w, self.proposal)
        return self.after

    def execute(self, relay=None):
        return ct.guest(self.env, self.rk, self.root, self.ticket, relay or self.transfer)

    def test_roundtrip_private_and_public(self):
        self.begin()
        delivery = self.execute()
        row = self.r.trial("demo", "launched")
        self.assertIsNone(row["outcome"])
        self.assertFalse(self.w.db.execute("SELECT * FROM trials").fetchall())
        answer = ct.verify(self.r, "demo", delivery)
        self.assertEqual(answer, ct.report(self.r, "demo"))
        self.assertTrue(answer["independently_rescored"])
        self.assertEqual(answer["counts"], {"edit": 240})
        self.assertFalse(answer["eligible_for_human_review"] or answer["automatic_promotion"])
        self.assertIsNone(answer["graded_edit"])
        self.assertEqual(answer["attestation"], "scripted-only")
        proof = ct.report(self.r, "demo", export=True)
        audit = ct.audit(self.cfg, proof, log.latest(self.w))
        self.assertEqual(audit["result"], answer["result"])
        self.assertFalse(audit["private_trace_checked_by_auditor"])
        wire = stable([self.ticket, self.offer, self.dispatch, self.notice, delivery, proof])
        for private in (parse(row["secret"])["seed"].encode(), b"fixture:correct", b'"raw"',
                        b'"generated_ids"', b'"traces"', b'"score"', b'"secret"', b'"private"'):
            self.assertNotIn(private, wire)
        with self.assertRaises(ValueError):
            ct.verify(self.r, "demo", delivery)
        with self.assertRaises(ValueError):
            ct.release(self.r, "demo", self.offer, self.before)
        with self.assertRaises(ValueError):
            ct.audit(self.cfg, proof, self.before)
        altered = deepcopy(proof["data"])
        altered["certificate"]["data"]["metric"]["edit_reward"] = 1
        with self.assertRaises(ValueError):
            ct.audit(self.cfg, packet(self.r.key, "ct-verified", altered), self.after)
        self.begin("second")
        self.assertEqual(ct.audit(self.cfg, proof, self.before), audit)
        self.assertEqual(ct.report(self.r, "demo"), answer)

    def test_no_unsigned_or_wrong_witness_reveal(self):
        for fault in ("no-seal", "foreign", "before", "changed"):
            with self.subTest(fault=fault):
                self.begin(fault)
                def relay(msg):
                    snap = self.transfer(msg)
                    if msg["purpose"] == "ct-offer":
                        return snap
                    if fault == "no-seal":
                        return self.proposal
                    if fault == "foreign":
                        snap["seal"] = packet(self.a.key, "ct-checkpoint", snap["seal"]["data"])
                    if fault == "before":
                        return self.before
                    if fault == "changed":
                        snap["leaves"][-1]["digest"] = identity("other")
                    return snap
                with patch.object(ct, "seal", wraps=ct.seal) as boxes:
                    with self.assertRaises(ValueError):
                        self.execute(relay)
                    self.assertEqual([x.args[-1] for x in boxes.call_args_list], ["jobs"])
                self.r.trial(fault, "launched")
                with self.assertRaises(ValueError):
                    ct.report(self.r, fault)

    def test_consistent_signatures_but_missing_inclusion(self):
        self.begin()
        def relay(msg):
            if msg["purpose"] == "ct-offer":
                return self.transfer(msg)
            _ = ct.result_leaf(self.cfg, self.dispatch["grant"], msg)
            other = dict(kind="result", run=self.leaf["run"], digest=identity("other"))
            return log.witness(self.w, log.append(self.a, other))
        with self.assertRaisesRegex(ValueError, "missing log inclusion"):
            self.execute(relay)

    def test_input_checkpoint_and_stale_offer(self):
        self.begin()
        def relay(offer):
            self.offer = offer
            with self.assertRaises(ValueError):
                ct.release(self.r, "demo", offer, self.head)
            raise InterruptedError
        with self.assertRaises(InterruptedError):
            self.execute(relay)
        self.r.trial("demo", "registered")
        self.begin("second")
        with self.assertRaisesRegex(ValueError, "stale session"):
            ct.release(self.r, "second", self.offer, self.before)
        self.r.trial("second", "registered")

    def test_dispatch_ciphertext_and_restarted_guest(self):
        self.begin()
        def corrupt(offer):
            dispatch = self.transfer(offer)
            first = "A" if dispatch["box"][0] != "A" else "B"
            return dict(dispatch, box=first + dispatch["box"][1:])
        with patch.object(ct.sb, "run", wraps=ct.sb.run) as worker:
            with self.assertRaises(InvalidTag):
                self.execute(corrupt)
            self.assertTrue(all(call.kwargs.get("probe") for call in worker.call_args_list))
        with self.assertRaisesRegex(ValueError, "unapproved dispatch"):
            self.execute(lambda _: self.dispatch)
        with self.assertRaises(ValueError):
            ct.issue(self.r, "demo", "edit", "guided", [self.file])

    def test_relay_cannot_supply_a_worker_return(self):
        self.begin()
        def inject(offer):
            dispatch = self.transfer(offer)
            return dict(dispatch, answers={"edit": "untrusted"})
        with patch.object(ct.jobs, "score", side_effect=AssertionError("unexpected scoring")):
            with self.assertRaisesRegex(ValueError, "dispatch fields"):
                self.execute(inject)
        self.assertEqual(log.latest(self.w), self.before)
        self.r.trial("demo", "launched")

    def test_relay_cannot_replace_return_or_result(self):
        self.begin()
        delivery = self.execute()
        with self.assertRaises(InvalidTag):
            ct.verify(self.r, "demo", dict(delivery, box=self.dispatch["box"]))
        with self.assertRaises(ValueError):
            ct.verify(self.r, "demo", dict(delivery, after=self.before))
        # Even with the reviewer's decryption material, reopening changed traces must fail.
        row = self.r.trial("demo", "launched")
        *_, key, session = ct.authorized(self.r, row, None)
        args = (key, session["box"], self.dispatch["grant"], "result")
        opened = ct.unseal(delivery["box"], *args)
        import base64
        raw = base64.b64decode(opened["traces"]["edit"])
        opened["traces"]["edit"] = base64.b64encode(b" " + raw).decode()
        with self.assertRaisesRegex(ValueError, "capture or prompt bytes changed"):
            ct.verify(self.r, "demo", dict(delivery, box=ct.seal(opened, *args)))
        self.r.trial("demo", "launched")
        self.assertTrue(ct.verify(self.r, "demo", delivery)["witnessed"])
        self.r.db.execute("UPDATE traces SET body=?", (b" " + raw,))
        with self.assertRaises(ValueError):
            ct.report(self.r, "demo", export=True)

    def test_signed_score_still_requires_independent_rescoring(self):
        self.begin()
        original = ct.jobs.score
        def wrong(*args):
            score = original(*args)
            score["edit_score"]["reward"] = 1
            return score
        with patch.object(ct.jobs, "score", side_effect=wrong):
            delivery = self.execute()
        with self.assertRaisesRegex(ValueError, "differs from reviewer"):
            ct.verify(self.r, "demo", delivery)
        with self.assertRaises(ValueError):
            ct.report(self.r, "demo", export=True)

    def test_changed_runtime_stops_before_offer(self):
        self.begin()
        with patch.object(ct.sb, "runtime", return_value={}):
            with self.assertRaisesRegex(ValueError, "engine drift"):
                self.execute(lambda _: self.fail("offered an unapproved engine"))
        self.r.trial("demo", "registered")

    def test_interrupted_worker_no_result(self):
        self.file.write_text("fixture:interrupt")
        self.begin()
        with self.assertRaisesRegex(ValueError, "isolated worker failed"):
            self.execute()
        self.assertEqual(log.latest(self.w), self.before)
        self.r.trial("demo", "launched")
        with self.assertRaises(ValueError):
            ct.report(self.r, "demo")

    def test_append_idempotence_fork_rollback_and_double_result(self):
        self.begin()
        self.assertEqual(log.append(self.a, self.leaf), self.head)
        self.assertEqual(log.witness(self.w, self.head), self.before)
        alt = dict(self.leaf, digest=identity("changed"))
        with self.assertRaises(ValueError):
            log.append(self.a, alt)
        forged = dict(leaves=[alt], head=packet(self.a.key, "ct-head", log.header(self.cfg, [alt])))
        with self.assertRaisesRegex(ValueError, "fork"):
            log.witness(self.w, forged)
        self.execute()
        with self.assertRaisesRegex(ValueError, "rollback"):
            log.witness(self.w, self.head)
        with self.assertRaisesRegex(ValueError, "repeated"):
            log.append(self.a, dict(self.result, digest=identity("other")))
        with ct.store(self.w.root, "witness") as reopened:
            self.assertEqual(log.latest(reopened), self.after)
            reopened.db.execute("UPDATE checkpoint SET value=?", (stable(self.before),))
            with self.assertRaisesRegex(ValueError, "drift"):
                log.latest(reopened)

    def test_distinct_roles_and_legacy_refusal(self):
        with self.assertRaises(ValueError):
            ct.policy_check(dict(self.cfg, witness=self.ak))
        with self.assertRaises(ValueError):
            ct.policy_check(dict(self.cfg, attestation={"kind": "sev-snp"}))
        with self.assertRaises(ValueError):
            ct.policy_check(dict(self.cfg, runtime=dict(self.cfg["runtime"], profile=ct.sb.REAL)))
        with self.assertRaises(ValueError):
            with ct.Store(self.r.root, "reviewer"):
                self.fail("legacy role")
        with self.assertRaises(ValueError):
            ct.policy(self.env, self.ak)
        with self.assertRaises(ValueError):
            log.witness(self.a, {})

    def test_merkle_shape(self):
        h = lambda data: sha256(data).digest()
        x, y, z = [h(b"\x00" + stable(i)) for i in range(3)]
        self.assertEqual(log.root([]), h(b"").hex())
        self.assertEqual(log.root([0]), x.hex())
        self.assertEqual(log.root([0, 1, 2]), h(b"\x01" + h(b"\x01" + x + y) + z).hex())

    def test_complete_log_and_fresh_reply(self):
        proofs = []
        for name in ("left", "right"):
            self.begin(name)
            ct.verify(self.r, name, self.execute())
            proofs.append(ct.report(self.r, name, export=True))
        nonce = identity("auditor-request")
        reply = log.answer(self.w, nonce)
        with self.assertRaisesRegex(ValueError, "stale witness"):
            log.current(self.cfg, reply, identity("different-request"))
        current = log.current(self.cfg, reply, nonce)
        self.assertEqual(ct.audit_all(self.cfg, proofs[::-1], current)["checked_results"], 2)
        for incomplete in (proofs[:1], proofs[1:]*2, proofs*2):
            with self.assertRaisesRegex(ValueError, "result certificate"):
                ct.audit_all(self.cfg, incomplete, current)


class HardwareBoundary(unittest.TestCase):
    """Parser/adapter tests only. These bytes are deliberately unsigned, never live evidence."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        for name in snp.CERTS:
            (self.directory / name).write_bytes(b"synthetic " + name.encode())
        self.ref = dict(kind="sev-snp", snpguest="0" * 64, measurement="23" * 48,
                        tcb="11" * 8, policy=0x30000, version=5,
                        certificates=snp.pins(snp.endorsements(self.directory)))
        self.session = dict(ticket=identity("ticket"), worker=identity("worker"), box=identity("box"))
        raw = bytearray(1184)
        raw[0] = 5
        raw[8:16] = self.ref["policy"].to_bytes(8, "little")
        raw[0x34] = 1
        raw[0x50:0x90] = snp.report_data(self.session)
        raw[0x90:0xc0] = bytes.fromhex(self.ref["measurement"])
        for i in (0x38, 0x180, 0x1e0, 0x1f0):
            raw[i:i+8] = bytes.fromhex(self.ref["tcb"])
        self.raw = bytes(raw)

    def test_refuse_untrusted_report_fields(self):
        snp.check_fields(self.ref, self.session, self.raw)
        for i in (0, 8, 0x30, 0x34, 0x38, 0x48, 0x50, 0x90, 0x180, 0x1e0, 0x1f0):
            with self.subTest(offset=i), self.assertRaises(ValueError):
                bad = bytearray(self.raw)
                bad[i] ^= 2
                snp.check_fields(self.ref, self.session, bad)
        for i in (18, 19):
            with self.assertRaisesRegex(ValueError, "debug or migration"):
                snp.validate(dict(self.ref, policy=self.ref["policy"] | (1 << i)))
        for field in self.session:
            with self.assertRaisesRegex(ValueError, "unrelated"):
                snp.check_fields(self.ref, {**self.session, field: identity("replay")}, self.raw)
        with self.assertRaises(ValueError):
            snp.check_fields(self.ref, self.session, self.raw[:-1])

    def test_no_fallback_when_tool_or_endorsements_missing(self):
        with patch.object(snp, "CLI", self.directory / "missing"):
            with self.assertRaises(FileNotFoundError):
                snp.quote(self.ref, self.session)
            with self.assertRaises(FileNotFoundError):
                snp.verify(self.ref, self.session, self.raw.hex(), self.directory)
        with self.assertRaisesRegex(ValueError, "endorsement directory"):
            snp.verify(self.ref, self.session, self.raw.hex(), None)
        (self.directory / "vcek.pem").write_bytes(b"other")
        with self.assertRaisesRegex(ValueError, "endorsement set"):
            snp.verify(self.ref, self.session, self.raw.hex(), self.directory)

    def test_verifier_requires_both_tool_checks(self):
        # Even a structurally matching report must pass a local chain and signature check.
        failed = subprocess.CalledProcessError(1, ["snpguest"])
        for results in ([failed], [None, failed]):
            with patch.object(snp, "invoke", side_effect=results) as run:
                with self.assertRaises(subprocess.CalledProcessError):
                    snp.verify(self.ref, self.session, self.raw.hex(), self.directory)
                self.assertEqual([x.args[1:3] for x in run.call_args_list],
                                 [("verify", "certs"), ("verify", "attestation")][:len(results)])
                self.assertTrue(all(len(x.args) == 4 + i for i, x in enumerate(run.call_args_list)))

    def test_fixture_offer_cannot_open_live_panel(self):
        issuer = Ed25519PrivateKey.generate()
        key = Ed25519PrivateKey.generate()
        cfg = dict(reviewer=ct.public(issuer), authority=identity("a"), witness=identity("w"),
                   runtime=dict(profile=ct.sb.REAL), attestation=self.ref)
        ticket = packet(issuer, "ct-inputs", dict(policy=identity(cfg), run=identity("r"),
                                                 challenge=identity("c"), reply=identity("k")))
        session = dict(self.session, ticket=identity(ticket), worker=ct.public(key))
        offer = packet(key, "ct-offer", dict(session=session, report=None))
        with self.assertRaises(ValueError):
            ct.verify_offer(cfg, ticket, offer, self.directory)


if __name__ == "__main__":
    unittest.main(verbosity=2)
