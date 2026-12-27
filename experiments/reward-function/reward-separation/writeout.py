from pinned import HOME, newfile, check, dump, lines
import io,csv,json

def report(name,content,build=False):
    path=HOME/"results"/name
    if name.endswith(".jsonl"):
        text=lines(content)
    elif name.endswith(".csv"):
        output=io.StringIO()
        headers=list(dict.fromkeys(k for row in content for k in row))
        w=csv.DictWriter(output,fieldnames=headers,lineterminator="\n")
        w.writeheader()
        for row in content:
            w.writerow({k: dump(x) if type(x) in (dict,list) else x for k,x in row.items()})
        text=output.getvalue()
    else:
        text=json.dumps(content,sort_keys=True,indent=2,allow_nan=False)+"\n"
    if build:
        newfile(path,text)
    check(path.read_bytes()==text.encode(),"output drift "+name)
    print("verified",name,flush=True)
