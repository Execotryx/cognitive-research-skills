"""SEV-SNP adapter. Both the verifier binary and the AMD endorsement files are local pins."""
import hashlib
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import tempfile

from cryptography import x509

from assignment import file_bytes
from pinned import check, sha
from receipts import identity, stable, token

CLI = Path("/usr/bin/snpguest")
CERTS = ("ark.pem", "ask.pem", "vcek.pem")
TEST = {"kind": "scripted-only"}


def unhex(value, n):
    check(type(value) is str and len(value) == n * 2 and bytes.fromhex(value).hex() == value,
          "expected canonical hex")
    return bytes.fromhex(value)


def validate(ref):
    check(set(ref) == {"kind", "snpguest", "certificates", "measurement", "policy", "tcb", "version"}
          and ref["kind"] == "sev-snp" and type(ref["version"]) is int and ref["version"] in (2, 3, 4, 5),
          "unsupported attestation reference")
    token(ref["snpguest"])
    token(ref["certificates"])
    check(any(unhex(ref["measurement"], 48)) and any(unhex(ref["tcb"], 8)), "missing hardware pins")
    check(type(ref["policy"]) is int and 0 < ref["policy"] < 2**64 and
          not ref["policy"] & ((1 << 19) | (1 << 18)), "debug or migration forbidden")


def endorsements(directory):
    return {f: file_bytes(Path(directory) / f, 65536) for f in CERTS}


def pins(certs):
    return identity({name: hashlib.sha256(body).hexdigest() for name, body in certs.items()})


def check_validity(certs):
    """Local verifier time only. Chain and report checks are still mandatory."""
    now = datetime.now(timezone.utc)
    for name in CERTS:
        parsed = x509.load_pem_x509_certificates(certs[name])
        check(len(parsed) == 1, "expected exactly one certificate in " + name)
        cert = parsed[0]
        check(cert.not_valid_before_utc <= now <= cert.not_valid_after_utc,
              "outside certificate validity period: " + name)


def reference(directory, measurement, policy, tcb, version):
    certs = endorsements(directory)
    check_validity(certs)
    ref = dict(kind="sev-snp", snpguest=sha(CLI), certificates=pins(certs),
               measurement=measurement, policy=policy, tcb=tcb, version=version)
    validate(ref)
    return ref


def report_data(session):
    return hashlib.sha512(b"reward-separation/benchct/session/v1\0" + stable(session)).digest()


def invoke(ref, *args):
    # No command or path from a relay, ticket, or report. No KDS/network fetches.
    check(sha(CLI) == ref["snpguest"], "unapproved snpguest binary")
    subprocess.run([CLI, *args], check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=60, env={"PATH": "/usr/bin:/bin"})


def quote(ref, session):
    validate(ref)
    with tempfile.TemporaryDirectory() as d:
        target, request = Path(d) / "report.bin", Path(d) / "request.bin"
        request.write_bytes(report_data(session))
        invoke(ref, "report", target, request, "--vmpl", "0")
        return file_bytes(target, 1184).hex()


def check_fields(ref, session, raw):
    """AMD 56860, ATTESTATION_REPORT. Require the exact approved settled TCB, in wire order."""
    validate(ref)
    def number(start, n=4):
        return int.from_bytes(raw[start:start+n], "little")
    check(len(raw) == 1184 and number(0) == ref["version"] and number(8, 8) == ref["policy"]
          and number(0x30) == 0 and number(0x34) == 1 and number(0x48) in (0, 1),
          "unexpected SNP format, policy, VMPL or signing key")
    check(raw[0x50:0x90] == report_data(session), "stale or unrelated SNP report")
    check(raw[0x90:0xc0].hex() == ref["measurement"], "unapproved launch measurement")
    check(all(raw[pos:pos+8].hex() == ref["tcb"] for pos in (0x38, 0x180, 0x1e0, 0x1f0)),
          "unapproved platform TCB")


def verify(ref, session, report, directory):
    raw = unhex(report, 1184)
    check_fields(ref, session, raw)
    check(directory is not None, "reviewer endorsement directory required")
    certs = endorsements(directory)
    check(pins(certs) == ref["certificates"], "unapproved endorsement set")
    check_validity(certs)
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        folder = root / "certs"
        folder.mkdir(mode=0o700)
        for name, data in certs.items():
            (folder / name).write_bytes(data)
        path = root / "report.bin"
        path.write_bytes(raw)
        invoke(ref, "verify", "certs", folder)
        # Default verification includes BOTH the endorsement TCB and the report signature.
        invoke(ref, "verify", "attestation", folder, path)
