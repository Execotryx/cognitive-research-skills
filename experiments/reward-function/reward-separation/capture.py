"""Evaluator-owned snapshots. The trust boundary is the capture process, not a worker label."""
from dataclasses import dataclass
from pinned import VIEWS, check, digest, dump, parse, v2

def _material(bank,rows):
    check(type(rows) is dict and rows and set(rows)==set(bank),"incomplete panel")
    records=[]
    for c in sorted(bank):
        group=rows[c]
        check(type(group) is dict and set(group)==set(VIEWS)==set(bank[c]),"incomplete views")
        for v in VIEWS:
            text=group[v]
            check(type(text) is str,"answer must be text")
            text.encode("utf8")
            # Insertion order matters to the model. Never canonicalize the presented card.
            records.append([c,v,digest(dump(bank[c][v].card)),text])
    return dump(records)

@dataclass(frozen=True,slots=True)
class Snapshot:
    channel:str
    run:str
    arm:str
    panel:str
    binding:str
    parent:str
    payload:str
    commit:str

    def read(self,bank):
        header=(self.channel,self.run,self.arm,self.panel,self.binding,self.parent)
        check(self.commit==digest(dump([*header,self.payload])),"altered capture")
        rows={}
        for c,v,_,raw in parse(self.payload):
            rows.setdefault(c,{})[v]=raw
        check(_material(bank,rows)==self.payload,"input or order drift")
        return rows

def _capture(bank,rows,channel,run,arm,panel,binding,parent):
    payload=_material(bank,rows)
    head=(channel,run,arm,panel,binding,parent)
    check(all(type(x) is str and x for x in head[:-1]),"unbound snapshot")
    return Snapshot(*head,payload,digest(dump([*head,payload])))

def seal_raw(bank,rows,*,run,arm,panel,binding):
    """Call only from trusted pre-tool ingestion. Prior exposure cannot be inferred from text."""
    return _capture(bank,rows,"unaided",run,arm,panel,binding,"")

def unaided(bank,snap):
    check(type(snap) is Snapshot and snap.channel=="unaided" and snap.parent=="","raw capture required")
    return snap.read(bank)

def branch(bank,snap,rows,channel):
    unaided(bank,snap)
    check(channel in {"result_only","assisted","retry","failed_tool"},"invalid channel")
    return _capture(bank,rows,channel,snap.run,snap.arm,snap.panel,snap.binding,snap.commit)

def linked(bank,snap,after):
    unaided(bank,snap)
    check(type(after) is Snapshot and after.channel in {"result_only","assisted","retry","failed_tool"}
          and after.parent==snap.commit and
          (after.run,after.arm,after.panel,after.binding)==(snap.run,snap.arm,snap.panel,snap.binding),
          "wrong stage, parent, panel, arm or settings")
    return after.read(bank)

def strict_tally(bank,rows):
    """Always use the original scorer, including for comparison-only assisted tallies."""
    _material(bank,rows)
    groups={c:v2.score_group(g,rows[c]) for c,g in bank.items()}
    items=[s for t in groups.values() for s in t["items"].values()]
    return dict(n=len(items),valid=sum(i["valid"] for i in items),
                exact_answers=sum(i["exact"] for i in items),groups=len(groups),
                exact_groups=sum(g["exact"] for g in groups.values()),
                half_groups=sum(g["reward"]==.5 for g in groups.values()))
