"""BenchCT controls. Only isolated fixtures run here. Hardware tests use synthetic fields."""
from contextlib import ExitStack
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Barrier
import unittest
from unittest.mock import patch

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from cryptography.exceptions import InvalidTag
from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding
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
        original = self.ticket
        audit = ct.audit(self.cfg, proof, log.latest(self.w), expected_ticket=original)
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
            ct.audit(self.cfg, proof, self.before, expected_ticket=original)
        altered = deepcopy(proof["data"])
        altered["certificate"]["data"]["metric"]["edit_reward"] = 1
        with self.assertRaises(ValueError):
            ct.audit(self.cfg, packet(self.r.key, "ct-verified", altered), self.after, expected_ticket=original)
        self.begin("second")
        self.assertEqual(ct.audit(self.cfg, proof, self.before, expected_ticket=original), audit)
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


    def test_public_export_is_closed_to_unexpected_recorded_fields(self):
        self.begin()
        ct.verify(self.r, "demo", self.execute())
        row = self.r.trial("demo", "verified")
        receipt = parse(row["commitment"])
        receipt["diagnostic"] = "private-test-marker"
        self.r.db.execute("UPDATE trials SET commitment=?", (stable(receipt),))
        with self.assertRaises(ValueError):
            ct.report(self.r, "demo", export=True)

    def test_wrong_public_schema_is_not_a_valid_experiment(self):
        self.begin()
        ct.verify(self.r, "demo", self.execute())
        proof = ct.report(self.r, "demo", export=True)
        extra = packet(self.r.key, "ct-verified", dict(proof["data"], diagnostic="private-test-marker"))
        with self.assertRaises(ValueError):
            ct.audit(self.cfg, extra, self.after, expected_ticket=self.ticket)

    def test_mismatched_metric_must_fail_even_if_both_roles_agree(self):
        original = ct.summary
        def wrong(plan, data):
            return dict(original(plan, data), metric={"numerical_pass": True})
        self.begin()
        # Simulate the same serialization defect on both sides, with the right edit score.
        with patch.object(ct, "summary", side_effect=wrong):
            delivery = self.execute()
            with self.assertRaises(ValueError):
                ct.verify(self.r, "demo", delivery)

    def test_no_successful_result_audit_on_input_only_history(self):
        self.begin()
        with self.assertRaisesRegex(ValueError, "no logged results"):
            ct.audit_all(self.cfg, [], self.before)


    def test_public_number_cannot_differ_from_independent_result(self):
        original = ct.summary
        def wrong(plan, data):
            return dict(original(plan, data), metric={"edit_reward": -1.0})
        self.begin()
        with patch.object(ct, "summary", side_effect=wrong):
            delivery = self.execute()
            with self.assertRaisesRegex(ValueError, "public metric differs"):
                ct.verify(self.r, "demo", delivery)


    def test_only_pending_draws_can_be_released(self):
        self.begin()
        previous = dict(kind="result", run=self.leaf["run"], digest=identity("premature"))
        occupied = log.witness(self.w, log.append(self.a, previous))
        def relay(offer):
            with self.assertRaisesRegex(ValueError, "already has a result"):
                ct.release(self.r, "demo", offer, occupied)
            self.r.trial("demo", "registered")
            raise InterruptedError
        with self.assertRaises(InterruptedError):
            self.execute(relay)

    def test_capacity_reserved_for_each_result(self):
        with patch.object(log, "LIMIT", 4):
            self.begin("first")
            self.begin("second")
            third = ct.issue(self.r, "third", "edit", "guided", [self.file])
            extra = ct.input_leaf(self.cfg, third)
            with self.assertRaisesRegex(ValueError, "result capacity"):
                log.append(self.a, extra)
            self.assertEqual(len(log.latest(self.a, witnessed=False)["leaves"]), 2)
            altered = self.before["leaves"] + [extra]
            proposed = dict(leaves=altered, head=packet(self.a.key, "ct-head", log.header(self.cfg, altered)))
            with self.assertRaisesRegex(ValueError, "result capacity"):
                log.witness(self.w, proposed)
            self.assertEqual(log.latest(self.w), self.before)
            self.assertTrue(ct.verify(self.r, "second", self.execute())["witnessed"])

    def test_ticket_has_one_serialization_before_logging(self):
        ticket = ct.issue(self.r, "ticket", "edit", "plain", [self.file])
        variant = dict(ticket, signature=" " + ticket["signature"])
        with self.assertRaisesRegex(ValueError, "signature encoding"):
            ct.input_leaf(self.cfg, variant)
        self.assertIsNone(log.latest(self.a, witnessed=False))
        self.assertEqual(ct.input_leaf(self.cfg, ticket)["digest"], identity(ticket))

    def test_ledger_retains_approved_role_bindings(self):
        for role, book in zip(ct.ROLES, (self.r, self.a, self.w)):
            with self.subTest(role=role):
                other = "authority" if role == "witness" else "witness"
                changed = dict(self.cfg)
                changed[other] = identity("different custodian")
                changed["evaluator"] = changed["authority"]
                book.db.execute("UPDATE config SET policy=?", (stable(changed),))
                with self.assertRaises(ValueError), ct.store(book.root, role):
                    pass
                book.db.execute("UPDATE config SET policy=?, peer=?", (stable(self.cfg), identity("changed peer")))
                with self.assertRaises(ValueError), ct.store(book.root, role):
                    pass


    def test_single_audit_requires_the_original_ticket(self):
        self.begin("first")
        first = self.ticket
        ct.verify(self.r, "first", self.execute())
        first_proof = ct.report(self.r, "first", export=True)
        self.begin("second")
        ct.verify(self.r, "second", self.execute())
        second_proof = ct.report(self.r, "second", export=True)
        with self.assertRaisesRegex(ValueError, "original ticket"):
            ct.audit(self.cfg, second_proof, self.after)
        with self.assertRaisesRegex(ValueError, "different ticket"):
            ct.audit(self.cfg, second_proof, self.after, expected_ticket=first)
        with self.assertRaisesRegex(ValueError, "different ticket"):
            ct.audit(self.cfg, first_proof, self.after, expected_ticket=self.ticket)
        checked = ct.audit(self.cfg, first_proof, self.after, expected_ticket=first)
        self.assertEqual(checked["inputs"], first["data"]["run"])

    def test_edit_certificates_identify_the_historical_arm(self):
        self.begin()
        ct.verify(self.r, "demo", self.execute())
        proof = ct.report(self.r, "demo", export=True)
        self.assertEqual(proof["data"]["certificate"]["data"].get("arm"), "guided")

    def test_whole_log_consumes_proofs_incrementally(self):
        self.begin()
        ct.verify(self.r, "demo", self.execute())
        proof = ct.report(self.r, "demo", export=True)
        self.assertEqual(ct.audit_all(self.cfg, iter([proof]), self.after)["checked_results"], 1)
        with self.assertRaisesRegex(ValueError, "result certificate"):
            ct.audit_all(self.cfg, iter([]), self.after)
        with self.assertRaisesRegex(ValueError, "result certificate"):
            ct.audit_all(self.cfg, iter([proof, proof]), self.after)


    def test_racing_release_issues_one_encrypted_dispatch(self):
        self.begin()
        ready = Barrier(2)
        def release(offer):
            with ct.store(self.root / "reviewer", "reviewer") as book:
                ready.wait(timeout=10)
                try:
                    return ct.release(book, "demo", offer, self.before)
                except ValueError as exc:
                    self.assertIn("spent trial", str(exc))
                    return None
        def relay(message):
            if message["purpose"] != "ct-offer":
                return self.transfer(message)
            with ThreadPoolExecutor(2) as pool:
                dispatches = [x for x in pool.map(release, [message, message]) if x]
            self.assertEqual(len(dispatches), 1)
            self.dispatch = dispatches[0]
            return self.dispatch
        self.assertTrue(ct.verify(self.r, "demo", self.execute(relay))["independently_rescored"])

    def test_reverse_delivery_preserves_latest_prefix(self):
        self.begin("first")
        first = self.execute()
        self.begin("second")
        second = self.execute()
        with self.assertRaises(ValueError):
            ct.verify(self.r, "first", second)
        ct.verify(self.r, "second", second)
        ct.verify(self.r, "first", first)
        self.assertEqual(log.latest(self.r), self.after)
        proofs = [ct.report(self.r, name, export=True) for name in ("first", "second")]
        self.assertEqual(ct.audit_all(self.cfg, proofs, log.latest(self.w))["checked_results"], 2)

    def test_reopened_custodians_replay_same_decision(self):
        self.begin()
        delivery = self.execute()
        original = ct.verify(self.r, "demo", delivery)
        with ct.store(self.w.root, "witness") as w, ct.store(self.r.root, "reviewer") as r:
            current = log.current(self.cfg, log.answer(w, identity("fresh")), identity("fresh"))
            proof = ct.report(r, "demo", export=True)
            result = ct.audit(self.cfg, proof, current, expected_ticket=self.ticket)
            self.assertEqual(result["result"], original["result"])
            self.assertEqual(ct.report(r, "demo"), original)
            self.assertFalse(result["automatic_promotion"])

    def test_release_metric_is_boolean_and_has_no_edit_arm(self):
        tag = {"run": identity("fixture")}
        for mode in ("skill", "repair"):
            claims = dict(profile="scripted", mode=mode, arm=None, binding=tag,
                          artifacts=identity("candidate"), body=identity("body"),
                          metric={"numerical_pass": True}, automatic_promotion=False)
            ct.check_claims(claims, "scripted", tag)
            for change in (dict(metric={"numerical_pass": 1}), dict(arm="plain"),
                           dict(automatic_promotion=True), dict(body=None), dict(metric={"edit_reward": 1})):
                with self.subTest(mode=mode, field=next(iter(change))), self.assertRaises(ValueError):
                    ct.check_claims(dict(claims, **change), "scripted", tag)

    def test_imported_history_pin_survives_reopen(self):
        history = self.root / "prior.txt"
        prior = sorted([identity("one"), identity("two")])
        history.write_text("\n".join(prior) + "\n")
        root = self.root / "migrated"
        ct.initialize(root, "reviewer")
        env = ct.configure(root, self.ak, self.wk, history=history)
        with ct.store(root, "reviewer") as r:
            self.assertEqual(r.reserved("imported"), prior)
            self.assertEqual(env["data"]["imported"], identity(prior))
            r.db.execute("DELETE FROM observations WHERE campaign='imported'")
            with self.assertRaisesRegex(ValueError, "imported history drift"):
                ct.issue(r, "new", "skill", None, [self.make_incumbent(), self.file])

    def make_incumbent(self):
        path = self.root / "incumbent"
        path.write_text("fixture:incumbent")
        return path


class HardwareBoundary(unittest.TestCase):
    """Parser/adapter tests only. These bytes are deliberately unsigned, never live evidence."""
    def example_cert(self, name, start=-1, end=1):
        # Disposable, self-issued test data for the validity window check, never an AMD endorsement.
        key = Ed25519PrivateKey.generate()
        subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "test " + name)])
        now = datetime.now(timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject)
                .public_key(key.public_key()).serial_number(1)
                .not_valid_before(now + timedelta(days=start)).not_valid_after(now + timedelta(days=end))
                .sign(key, None))
        return cert.public_bytes(Encoding.PEM)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        for name in snp.CERTS:
            (self.directory / name).write_bytes(self.example_cert(name))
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

    def test_adapter_checks_validity_independently_of_tool_status(self):
        # Simulate a successful external process in both arms. Vary only the pinned certificate.
        with patch.object(snp, "invoke") as run:
            snp.verify(self.ref, self.session, self.raw.hex(), self.directory)
            self.assertEqual(run.call_count, 2)
            for name in snp.CERTS:
                path = self.directory / name
                original = path.read_bytes()
                for period in ((-3, -2), (2, 3)):
                    with self.subTest(name=name, period=period):
                        run.reset_mock()
                        path.write_bytes(self.example_cert(name, *period))
                        ref = dict(self.ref, certificates=snp.pins(snp.endorsements(self.directory)))
                        with self.assertRaisesRegex(ValueError, "validity"):
                            snp.verify(ref, self.session, self.raw.hex(), self.directory)
                        run.assert_not_called()
                path.write_bytes(original)

    def test_reference_rejects_malformed_or_ambiguous_endorsement(self):
        path = self.directory / "ask.pem"
        original = path.read_bytes()
        with patch.object(snp, "CLI", self.directory / "ark.pem"):
            for body in (b"not a certificate", original + self.example_cert("other")):
                with self.subTest(size=len(body)), self.assertRaises(ValueError):
                    path.write_bytes(body)
                    snp.reference(self.directory, self.ref["measurement"], self.ref["policy"],
                                  self.ref["tcb"], self.ref["version"])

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
