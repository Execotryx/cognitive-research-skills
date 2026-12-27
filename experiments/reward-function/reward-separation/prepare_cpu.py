"""Install one local CPU runtime from the two pinned llama.cpp archives and GGUF."""
from pathlib import Path
import tempfile
import tarfile
import shutil
import subprocess
from pinned import HOME, check, sha
from sandbox_runner import MODEL

FILES = {"q35.gguf": MODEL,
         "llama.tar.gz": "bae7c0b5fb88203158e48c78875c14a8e80181492e216987e08e392c50e48add",
         "src.tar.gz": "ab24b12e4cca98d8485866795ec2ac1db3b27a04617ef406c43de5931e7f877d"}


def install(directory, source):
    directory.mkdir(mode=0o700)
    libs = directory / "libs"
    libs.mkdir()
    with tempfile.TemporaryDirectory(dir=directory.parent) as tmpdir:
        tmp = Path(tmpdir)
        for name, digest in FILES.items():
            src = source/name
            check(not src.is_symlink() and src.is_file(), "missing regular file " + name)
            dst = (directory if name == "q35.gguf" else tmp) / name
            shutil.copyfile(src, dst)
            check(sha(dst) == digest, "unapproved " + name)
            if name.endswith(".gz"):
                with tarfile.open(dst) as bundle:
                    bundle.extractall(tmp, filter="data")
        binaries = tmp/"llama-b13714"
        for lib in sorted(binaries.glob("*.so*")):
            check(lib.is_file() and lib.resolve().is_relative_to(binaries), "unexpected library")
            shutil.copyfile(lib, libs/lib.name)
        # GCC embeds header paths in assertions. Use the same relative paths in
        # both builds so the private staging directory never changes the hash.
        root = Path("llama.cpp-b13714")
        shutil.copyfile(HOME/"live-stream.cpp", tmp/"live-stream.cpp")
        subprocess.run(["/usr/bin/g++", "-std=c++17", "-O2", "-Wall", "-Wextra",
                        "-I", root/"include", "-I", root/"ggml/include", "-I", root/"vendor",
                        "live-stream.cpp", "-L", libs, "-Wl,-rpath,$ORIGIN/libs",
                        "-lllama", "-lggml", "-lggml-base", "-o", directory/"live-stream"],
                       check=True, env={"PATH":"/usr/bin:/bin"}, cwd=tmp)
