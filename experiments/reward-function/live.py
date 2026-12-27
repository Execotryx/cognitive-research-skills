"""One-host, single-authorized development run through unmodified CLI commands."""
from pathlib import Path
import datetime, json, os, subprocess, sys, time
os.umask(0o077)
root=Path(__file__).resolve().parent
h=root/'reward-separation'
private=root/'private'
d=root/'evidence/live'
d.mkdir(exist_ok=False)
campaign='local-reviewer-edit'
def check(ok):
    if not ok: raise ValueError('unexpected behavior')
def date():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5))).isoformat(timespec='seconds')
def cmd(role,*args):
    return [sys.executable,'-I','-B',h/(role+'.py'),private/role,*args]
def call(role,*args):
    return json.loads(subprocess.check_output(cmd(role,*args),cwd=private,timeout=180))
def save(name,data):
    f=d/(name+'.json')
    with f.open('x') as out:
        json.dump(data,out,sort_keys=True,indent=2)
        out.write('\n')
    return f
def e(*args): return call("evaluator",*args)
def r(*args): return call("reviewer",*args)
def deny(reason,role,*args):
    p=subprocess.run(cmd(role,*args),capture_output=True,timeout=120,cwd=private)
    check(p.returncode and not p.stdout and reason.encode() in p.stderr)
    return reason
start=time.monotonic()
timing=dict(start=date(),campaign=campaign)
setup=e('preflight')
ref=json.loads((root/'evidence/reference.json').read_text())
check(setup['runtime_pin']==ref['runtime_pin'])
check(setup['profile']=='qwen35' and all(setup['sandbox'].values()))
save('preflight',setup)
for name in ['identity','reviewer','enrollment']:
    save(name,json.loads((private/(name+'.json')).read_text()))
editor=d/'editor.txt'
editor.write_text('Review this draft independently using only the supplied observations.')
expected=private/'reviewer-copy.txt'
expected.write_text('Review this draft independently using only the supplied observations.')
selection=save('selection',r('select',campaign,'edit',expected,'--arm','guided'))
check(r('resend',campaign)==json.loads(selection.read_text()))
p=save('proposal',e('reserve',selection,editor))
check(json.loads(p.read_text())['data']==json.loads(selection.read_text())['data']['plan'])
g=save('approval',r('approve',p,campaign,'edit',expected,'--arm','guided'))
request=d/'start.json'
with subprocess.Popen(cmd('evaluator','run',g,request),cwd=private,stdin=subprocess.PIPE,
                      stdout=subprocess.PIPE,stderr=subprocess.PIPE) as w:
    end=time.monotonic()+120
    while not (request.is_file() and request.read_bytes().endswith(b'\n')):
        check(w.poll() is None and time.monotonic()<end)
        time.sleep(.05)
    ticket=r('permit',request)
    save('permit',ticket)
    timing['permit']=date()
    print('Approved and granted one launch',date(),flush=True)
    launched=time.monotonic()
    w.stdin.write(json.dumps(ticket).encode()+b'\n')
    w.stdin.flush()
    w.stdin.close()
    w.stdin=None
    negative={'second_launch':deny('unknown or spent trial','reviewer','permit',request)}
    while w.poll() is None:
        try:
            w.wait(timeout=45)
        except subprocess.TimeoutExpired:
            print(date(),'Running',round(time.monotonic()-launched),'seconds',flush=True)
    raw,err=w.communicate()
    check(w.returncode==0)
timing['returned']=date()
timing['dispatch_seconds']=round(time.monotonic()-launched,3)
c=save('commitment',json.loads(raw))
check('score' not in json.loads(raw)['data'])
ack=save('ack',r('commit',c))
delivery=d/'traces'
outcome=e('reveal',ack,'--evidence',delivery)
o=save('outcome',outcome)
changed=json.loads(o.read_text())
changed['data']['automatic_promotion']=True
bad=private/'tampered.json'
bad.write_text(json.dumps(changed))
negative['tamper']=deny('unapproved signer or altered record','reviewer','verify',bad)
report=r('verify',o,'--evidence',delivery)
check(report['independently_rescored'])
save('report',report)
check(report==r('report',campaign) and not report['automatic_promotion']
      and not report['eligible_for_human_review'] and report['counts']=={'edit':240})
audit=e('audit',campaign)
save('audit',audit)
check(audit['reproduced'] and report==r('report',campaign))
save('controls',negative)
for role in ['reviewer','evaluator']:
    save(role+'-history',call(role,'history'))
timing.update(end=date(),elapsed_seconds=round(time.monotonic()-start,3))
save('timing',timing)
print(timing,report,flush=True)
check(report['status']=='completed' and report['graded_edit'] is not None)
