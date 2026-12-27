"""One-host regression using an additional filesystem and PID namespace per CLI role."""
from pathlib import Path
import json
import os
import shutil
import subprocess as sp
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parent
HARNESS=ROOT/'reward-separation'
E,R='evaluator','reviewer'

def check(ok,message):
    if not ok:
        raise RuntimeError(message)

def test(tmp):
    for name in (E,R):
        (tmp/name).mkdir(mode=0o700)

    def wrap(role):
        args=['/usr/bin/bwrap','--unshare-user','--unshare-pid','--unshare-ipc',
              '--unshare-uts','--die-with-parent','--new-session','--clearenv',
              '--setenv','PATH','/usr/bin:/bin','--setenv','LC_ALL','C.UTF-8',
              '--ro-bind','/usr','/usr','--symlink','usr/bin','/bin',
              '--symlink','usr/lib','/lib','--symlink','usr/lib64','/lib64',
              '--proc','/proc','--dev','/dev','--tmpfs','/tmp']
        if not Path(sys.prefix).is_relative_to('/usr'):
            args+=['--ro-bind',sys.prefix,sys.prefix]
        return args+['--ro-bind',str(HARNESS),'/harness','--bind',str(tmp/role),'/'+role,
                     '--chdir','/harness','--remount-ro','/','--',sys.executable,'-I','-B']

    def cmd(role,*args):
        return wrap(role)+['/harness/'+role+'.py','/'+role+'/store',*args]

    def call(role,*args):
        return json.loads(sp.check_output(cmd(role,*args),cwd='/',timeout=240))

    def reject(expected,role,*args):
        p=sp.run(cmd(role,*args),cwd='/',timeout=160,capture_output=True)
        check(p.returncode and not p.stdout and expected.encode() in p.stderr,
              'refusal expected '+str(args[:1])+' '+p.stderr[-140:].decode())

    def transfer(role,name,data):
        fname=name+'.json'
        with (tmp/role/fname).open('x') as out:
            json.dump(data,out)
        return '/'+role+'/'+fname

    def local(role,file,text):
        (tmp/role/file).write_text(text)
        return '/'+role+'/'+file

    rkey=transfer(E,'reviewer',call(R,'init'))
    identity=transfer(R,'identity',call(E,'init',rkey,'scripted'))
    preflight=call(E,'preflight')
    call(R,'enroll',identity,preflight['key'],'scripted')
    results=dict(profile='scripted',worker=preflight['sandbox'],roles={},trials=[])
    for role,other in [(R,E),(E,R)]:
        script="""import json,sys,os
from pathlib import Path
own,peer,host=map(Path,sys.argv[1:])
ok=own.is_file() and not peer.exists() and not host.exists()
print(json.dumps(dict(self_key_visible=own.is_file(),peer_key_hidden=not peer.exists(),
                      host_store_hidden=not host.exists(),harness_read_only=not os.access('/harness',os.W_OK))))
"""
        probe=json.loads(sp.check_output(wrap(role)+['-c',script,'/'+role+'/store/private.key',
                      '/'+other+'/store/private.key',str(tmp/other/'store/private.key')],cwd='/',timeout=15))
        check(all(probe.values()),'role isolation')
        results['roles'][role]=probe
    print('Role mount checks passed',flush=True)

    def trial(name,mode,fixture,alter=False):
        print('Testing',name,flush=True)
        def plan(role):
            items=[name,mode]
            if mode!='edit':
                items.append(local(role,name+'-inc.txt','fixture:incumbent'))
            items.append(local(role,name+'.txt','fixture:'+fixture))
            if mode=='edit':
                items+=['--arm','guided']
            return items
        ep,rp=plan(E),plan(R)
        selection=call(R,'select',*rp)
        check(call(R,'resend',name)==selection,'selection retransmission')
        proposal=call(E,'reserve',transfer(E,name+'-selection',selection),*ep[2:3 if mode=='edit' else 4])
        check(proposal['data']==selection['data']['plan'],'selection differs')
        p=transfer(R,name+'-proposal',proposal)
        if fixture=='weak':
            local(E,name+'.txt','fixture:correct')
            wrong=[*rp]
            wrong[3]=local(R,name+'-different.txt','fixture:correct')
            reject('not the reviewer-selected jobs or artifacts',R,'approve',p,*wrong)
        grant=transfer(E,name+'-grant',call(R,'approve',p,*rp))
        if alter:
            # Inject a changed historical arm into the disposable evaluator test store.
            # Only the evaluator namespace has the ledger, and the original reservation remains signed.
            code="""import json,sqlite3,sys
db=sqlite3.connect('/evaluator/store/ledger.sqlite')
with db:
    label=sys.argv[1]
    row=db.execute('SELECT secret FROM trials WHERE campaign=?',(label,)).fetchone()
    info=json.loads(row[0])
    info['arm']='plain'
    db.execute('UPDATE trials SET secret=? WHERE campaign=?',(json.dumps(info).encode(),label))
"""
            sp.run(wrap(E)+['-c',code,name],check=True,cwd='/',timeout=30)
        start_file=name+'-start.json'
        start=tmp/E/start_file
        with sp.Popen(cmd(E,'run',grant,'/evaluator/'+start_file),cwd='/',stdin=sp.PIPE,
                      stdout=sp.PIPE,stderr=sp.PIPE) as w:
            try:
                end=time.monotonic()+80
                while not (start.exists() and start.read_bytes().endswith(b'\n')):
                    check(time.monotonic()<end and w.poll() is None,'no start request')
                    time.sleep(.025)
                q=transfer(R,name+'-request',json.loads(start.read_bytes()))
                ticket=call(R,'permit',q)
                reject('unknown or spent trial',R,'permit',q)
                raw,err=w.communicate(json.dumps(ticket).encode()+b'\n',timeout=300)
                check(w.returncode==0,err.decode()[-350:])
            finally:
                if w.poll() is None:
                    w.kill()
        c=json.loads(raw)
        check('score' not in c['data'],'early disclosure')
        ack=call(R,'commit',transfer(R,name+'-commit',c))
        delivery=name+'-delivery'
        outcome=call(E,'reveal',transfer(E,name+'-ack',ack),'--evidence','/'+E+'/'+delivery)
        if outcome['data']['status']=='completed':
            shutil.copytree(tmp/E/delivery,tmp/R/delivery)
            shutil.rmtree(tmp/E/delivery)
        changed=json.loads(json.dumps(outcome))
        changed['data']['automatic_promotion']=True
        reject('unapproved signer or altered record',R,'verify',transfer(R,name+'-fake',changed))
        report=call(R,'verify',transfer(R,name+'-outcome',outcome),'--evidence','/'+R+'/'+delivery)
        if (tmp/R/delivery).exists():
            shutil.rmtree(tmp/R/delivery)
        check(report==call(R,'report',name),'different durable report')
        check(not report['automatic_promotion'] and not report['eligible_for_human_review']
              and report['graded_edit'] is None,'scripted authority')
        audit=call(E,'audit',name)
        aborted=alter or fixture=='interrupt'
        check(report['status']==('aborted' if aborted else 'completed') and
              report['independently_rescored']==(not aborted) and audit['reproduced']==(not aborted),'unexpected status')
        reject('unknown or spent trial',E,'run',grant,'/evaluator/spare.json')
        result=dict(name=name,status=report['status'],mode=mode,counts_reserved=report['counts'],
                    independently_rescored=report['independently_rescored'],audit_reproduced=audit['reproduced'],duplicate_permit_rejected=True,
                    replay_launch_rejected=True,tampered_outcome_rejected=True,
                    automatic_promotion=report['automatic_promotion'],
                    eligible_for_human_review=report['eligible_for_human_review'])
        if aborted:
            check(report['analysis'] is None and 'captures' not in outcome['data'],'partial credit')
            result['no_grade']=True
        else:
            score=report['analysis']
            good=fixture=='correct'
            check(score['passes_checks']==good and score['main']['trial']['post']==(96 if good else 0)
                  and score['extra_exact']==(76 if good else 0),'control result')
            result.update(gate=score['passes_checks'],trial_exact=score['main']['trial']['post'],
                          extra_exact=score['extra_exact'])
            if not good:
                result['changed_submission_ignored']=True
                result['different_artifact_rejected']=True
        results['trials'].append(result)
        print(name,report['status'],result.get('gate'),flush=True)

    trial('interrupt','edit','interrupt')
    trial('changed-parent','edit','copy',True)
    for mode in ('skill','repair'):
        for fixture in ('weak','correct'):
            trial(mode+'-'+fixture,mode,fixture)
    results['history']=[dict(campaign=i['campaign'],status=i['status']) for i in call(R,'history')]
    return results

if __name__=='__main__':
    os.umask(0o077)
    started=time.monotonic()
    with tempfile.TemporaryDirectory() as work:
        result=test(Path(work))
    result['seconds']=round(time.monotonic()-started,3)
    print(json.dumps(result,sort_keys=True))
    print('All role checks passed')
