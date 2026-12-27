"""Evaluator-owned Linux launcher. Only inputs are frozen prompts and read-only dependencies."""
import ctypes as C
import errno
import fcntl
import hashlib
import os
from pathlib import Path
import selectors
import subprocess
import time
from contextlib import contextmanager
from pinned import HOME, ORIGINAL, check, sha, parse, dump

FIXTURE = "scripted"
REAL = "qwen35"
BWRAP = Path("/usr/bin/bwrap")
PYTHON = Path("/usr/bin/python3")
SOLVERS = ORIGINAL / "research-reward-v2/baseline/solvers.py"
MODEL = "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223"
WIDTH = 3
CAP = 192
TIMEOUT = {FIXTURE: 120, REAL: 7 * 86400}
# Deny socket creation at the system call boundary. No inherited socket descriptors.
BLOCK = """socket socketpair connect bind listen accept accept4 sendto recvfrom sendmsg
recvmsg sendmmsg recvmmsg shutdown io_uring_setup io_uring_register io_uring_enter
ptrace process_vm_readv process_vm_writev pidfd_getfd bpf mount umount2
setns unshare open_by_handle_at keyctl add_key request_key""".split()


def policy():
    """Export a native filter for bwrap. Any unsupported dependency stops execution."""
    lib = C.CDLL("libseccomp.so.2")
    ptr, integer, uint = C.c_void_p, C.c_int, C.c_uint32
    lib.seccomp_init.argtypes, lib.seccomp_init.restype = [uint], ptr
    lib.seccomp_release.argtypes, lib.seccomp_release.restype = [ptr], None
    lib.seccomp_syscall_resolve_name.argtypes = [C.c_char_p]
    lib.seccomp_rule_add.argtypes = [ptr, uint, integer, C.c_uint]
    lib.seccomp_export_bpf.argtypes = [ptr, integer]
    ctx = lib.seccomp_init(0x7fff0000)  # SCMP_ACT_ALLOW
    check(ctx, "cannot initialize seccomp")
    try:
        for name in BLOCK:
            num = lib.seccomp_syscall_resolve_name(name.encode())
            check(num >= 0 and lib.seccomp_rule_add(ctx, 0x50000 | errno.EPERM, num, 0) == 0,
                  "cannot deny " + name)
        fd = os.memfd_create("policy")
        try:
            check(lib.seccomp_export_bpf(ctx, fd) == 0, "seccomp export")
            return os.pread(fd, os.fstat(fd).st_size, 0)
        finally:
            os.close(fd)
    finally:
        lib.seccomp_release(ctx)


@contextmanager
def sealed(data):
    fd = os.memfd_create("immutable", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    try:
        with os.fdopen(fd, "wb", closefd=False) as f:
            f.write(data)
        fcntl.fcntl(fd, getattr(fcntl, "F_ADD_SEALS", 1033),
                    0x000f)
        os.lseek(fd, 0, os.SEEK_SET)
        yield fd
    finally:
        os.close(fd)


def runtime(profile, store):
    check(profile in (FIXTURE, REAL), "unknown profile")
    check(sha(SOLVERS) == "50e368e66b0c2be1fdf14a356c70befe7c3567e7d53992721d10cc7cb0b222aa",
          "fixture dependency drift")
    env = dict(profile=profile, tools=False, retries=0, network="socket-deny",
               bwrap=sha(BWRAP), filter=hashlib.sha256(policy()).hexdigest(),
               launcher=sha(Path(__file__)), width=WIDTH, cache=False,
               timeout_seconds=TIMEOUT[profile], decoder="scripted")
    if profile == FIXTURE:
        env.update(python=sha(PYTHON), worker=sha(HOME/"fixture_worker.py"), rules=sha(SOLVERS))
    else:
        directory = store/"engine"
        files = {}
        for file in sorted(directory.rglob("*")):
            check(not file.is_symlink() and (file.is_file() or file.is_dir()), "unapproved engine entry")
            if file.is_file():
                files[str(file.relative_to(directory))] = sha(file)
        check(files.get("q35.gguf") == MODEL and "live-stream" in files and
              any(k.startswith("libs/libllama.so") for k in files), "incomplete pinned runtime")
        env.update(files=files, model=MODEL, tokenizer=MODEL, decoder="greedy",
                   thinking=False, cpu_threads=4, max_tokens=CAP, context=8192,
                   source=sha(HOME/"live-stream.cpp"))
    return env


def run(profile, store, jobs, count, *, probe=False):
    """Use a fresh worker per arm. No submitter path, shell or inherited environment."""
    check(profile in TIMEOUT and type(jobs) is bytes and 0 < count <= 5392, "unknown workload")
    flags = ["--unshare-user", "--disable-userns", "--unshare-pid", "--unshare-ipc",
             "--unshare-uts", "--die-with-parent", "--new-session", "--cap-drop", "ALL",
             "--clearenv", "--setenv", "LC_ALL", "C", "--chdir", "/"]
    for dirname in ("lib", "lib64"):
        prefix = "/usr/" + dirname
        if Path(prefix).is_dir():
            flags.extend(["--ro-bind", prefix, prefix, "--symlink", prefix, "/"+dirname])
    if profile == FIXTURE or probe:
        flags.extend(["--ro-bind", str(PYTHON.resolve()), str(PYTHON),
                      "--ro-bind", str(HOME/"fixture_worker.py"), "/worker.py",
                      "--ro-bind", str(SOLVERS), "/rules.py"])
        cmd = [str(PYTHON), "-I", "-S", "-B", "/worker.py"]
        if probe:
            cmd.append("probe")
    else:
        # A proc-free root cannot resolve the ELF $ORIGIN using /proc/self/exe.
        flags.extend(["--ro-bind", str(store/"engine"), "/engine",
                      "--setenv", "LD_LIBRARY_PATH", "/engine/libs"])
        cmd = ["/engine/live-stream", "/engine/q35.gguf", "/engine/libs"]
    with sealed(policy()) as sec, sealed(jobs) as prompts:
        args = [str(BWRAP), *flags, "--remount-ro", "/", "--seccomp", str(sec), "--", *cmd]
        with subprocess.Popen(args, stdin=prompts, stdout=subprocess.PIPE, stderr=None if probe else subprocess.DEVNULL,
                              pass_fds=(sec,), cwd="/", env={}, close_fds=True) as child:
            try:
                end = time.monotonic() + (10 if probe else TIMEOUT[profile])
                out = bytearray()
                with selectors.DefaultSelector() as selector:
                    selector.register(child.stdout, selectors.EVENT_READ)
                    while True:
                        remaining = end - time.monotonic()
                        check(remaining > 0 and selector.select(remaining), "worker timeout")
                        block = os.read(child.stdout.fileno(), 65536)
                        if not block:
                            break
                        out += block
                        check(len(out) <= count * 16384, "excess output")
                check(child.wait(timeout=max(0.1, end-time.monotonic())) == 0, "isolated worker failed")
                return bytes(out)
            finally:
                if child.poll() is None:
                    child.kill()


def preflight(store):
    path = store / "private.key"
    check(path.is_file(), "missing private store")
    check(not any(p.resolve().is_relative_to(Path("/usr/lib"+s).resolve())
                  for p in (store, HOME) for s in ("", "64")), "store in system library path")
    proof = parse(run(FIXTURE, store, dump(str(path)).encode(), 1, probe=True))
    check(proof == {"no_sockets": True, "key_hidden": True, "no_host": True,
                    "no_writes": True, "sealed_input": True}, "sandbox unavailable")
    return proof
