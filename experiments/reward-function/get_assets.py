"""Optional download of the three exact upstream files. Existing files are verified in place."""
from pathlib import Path
import concurrent.futures
import hashlib
import json
import subprocess
import tempfile

URLS={
    'q35.gguf':(
        'https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/main/Qwen3.5-2B-Q4_K_M.gguf',
        'aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223'),
    'llama.tar.gz':(
        'https://github.com/ggml-org/llama.cpp/releases/download/b13714/llama-b13714-bin-ubuntu-x64.tar.gz',
        'bae7c0b5fb88203158e48c78875c14a8e80181492e216987e08e392c50e48add'),
    'src.tar.gz':(
        'https://codeload.github.com/ggml-org/llama.cpp/tar.gz/refs/tags/b13714',
        'ab24b12e4cca98d8485866795ec2ac1db3b27a04617ef406c43de5931e7f877d')}

def digest(file):
    with file.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def acquire(name):
    url,expected=URLS[name]
    dest=Path('assets')/name
    if dest.is_symlink():
        raise ValueError('symlink '+name)
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            part=Path(tmp)/name
            subprocess.run(['curl','-sSL','--fail','--connect-timeout','20','--max-time','1800',
                            '--retry','1','--proto','=https','--proto-redir','=https',url,'--output',part],
                           check=True)
            if digest(part)!=expected:
                raise ValueError('unexpected upstream content '+name)
            dest.hardlink_to(part)
    if not dest.is_file() or digest(dest)!=expected:
        raise ValueError('wrong file '+name)
    return dict(name=name,sha256=expected,validated=True)

if __name__=='__main__':
    Path('assets').mkdir(mode=0o700,exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        print(json.dumps(list(pool.map(acquire,URLS)),indent=2))
