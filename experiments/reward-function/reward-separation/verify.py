"""Verify the shipped implementation and replay all comparisons without a model."""
import sys
import argparse
import hashlib
from pathlib import Path
import subprocess
HERE=Path(__file__).resolve().parent

def verify_files():
    specified=set()
    for line in (HERE/"SHA256SUMS").read_text().splitlines():
        h,f=line.split("  ",1)
        p=HERE/f
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=h:
            raise ValueError(f"Package drift in {f}")
        specified.add(f)
    print("Verified",len(specified),"manifest entries",flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights",type=Path,help="optional exact GGUF to independently re-decode all 288 completions")
    parser.add_argument("--parents",action="store_true",help="also rerun both historical study verifiers")
    parser.add_argument("--archive-only",action="store_true",help="Historical replay and channel checks only")
    args=parser.parse_args()
    verify_files()
    def execute(script,*args,cwd=HERE):
        subprocess.run([sys.executable,"-B",str(script),*map(str,args)],cwd=cwd,check=True)
    for script in ("archive_test.py","live_results.py","review_analysis.py","stress_test.py","test_channels.py"):
        execute(script)
    if not args.archive_only:
        for script in ("test_independent.py","test_reviewer.py","test_benchct.py","demo.py"):
            execute(script)
    if args.parents or args.weights:
        import pinned
        if args.parents:
            for d in (pinned.AUDIT,pinned.AUDIT/"regression-study"):
                execute("verify.py",cwd=d)
        if args.weights:
            for t in sorted((HERE/"evidence").glob("*.trace.jsonl")):
                execute(pinned.ORIGINAL/"verify_tokens.py",args.weights.resolve(),t)
    verify_files()
    print("All checks passed.")

if __name__=="__main__":
    main()
