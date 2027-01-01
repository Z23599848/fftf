"""Generate allowlisted Markdown/SVG research reports; standard library only."""
import argparse
import csv
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re

MODES = ("historical", "synthetic")
COUNTS = ("target_assets", "eligible_assets", "sample_count", "complete_days",
          "tested_hypotheses", "significant_hypotheses", "training_selected_count",
          "candidate_count", "spectral_rows")
FIELDS = ("kind", "run_id", "run_attempt", "created_at", "workflow_outcome", "months",
          "split_days", *COUNTS)
START = "<!-- AUTO-REPORT:START -->"
END = "<!-- AUTO-REPORT:END -->"
OUTCOMES = {"success", "failure", "cancelled", "skipped", "unknown"}

def number(v):
    return v if type(v) is int and 0 <= v <= 10**15 else None

def timestamp(v):
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        if d.tzinfo is not None:
            return d.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError, OverflowError):
        pass
    return datetime.now(timezone.utc).isoformat()

def digits(v):
    v = str(v or "")
    return v if re.fullmatch(r"\d{1,24}", v) else ""

def sanitize(raw, mode, outcome=None, run_id=None, attempt=None):
    if raw.get("kind", mode) != mode:
        raise ValueError("Report mode mismatch")
    r = {"kind": mode, "created_at": timestamp(raw.get("created_at")),
         "run_id": digits(run_id or raw.get("run_id")),
         "run_attempt": digits(attempt or raw.get("run_attempt")) or "1"}
    state = outcome or raw.get("workflow_outcome", "unknown")
    r["workflow_outcome"] = state if state in OUTCOMES else "unknown"
    for k in COUNTS:
        r[k] = number(raw.get(k))
    months = raw.get("months")
    r["months"] = [v for v in months if isinstance(v, str) and
                   re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", v)][:12] if isinstance(months,list) and mode=="historical" else []
    split = raw.get("split_days")
    r["split_days"] = split if isinstance(split,list) and len(split)==3 and all(number(x) is not None for x in split) else []
    if mode == "historical":
        r.update(source="Binance Vision", source_url="https://data.binance.vision/",
                 licence="CC BY-NC-SA 4.0", licence_url="https://creativecommons.org/licenses/by-nc-sa/4.0/",
                 changes="Aggregate research counts only; no asset-level data, signals or fitted models.",
                 warning="Non-commercial benchmark; not evidence of achievable profits.")
    else:
        r.update(source="Seeded synthetic controls", warning="Artificial data; not market evidence.")
    return r

def atomic(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)

def read(path):
    if not path.exists():
        return None
    v = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(v,dict):
        raise ValueError("Expected JSON object")
    return v

def save_json(path, data):
    atomic(path, json.dumps(data, indent=2, allow_nan=False)+"\n")

def count(v):
    return f"{v:,}" if type(v) is int else "Unavailable"

def key(r):
    return (r["kind"], r["run_id"] or r["created_at"], r["run_attempt"])

def update_history(path, records):
    entries = {}
    if path.exists():
        with path.open(newline="",encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                for k in COUNTS:
                    row[k] = int(row[k]) if str(row.get(k,"")).isdigit() else None
                for k in ("months","split_days"):
                    row[k] = json.loads(row.get(k) or "[]")
                if row.get("kind") in MODES:
                    r = sanitize(row,row["kind"])
                    entries[key(r)] = r
    for r in records:
        entries[key(r)] = r
    rows = sorted(entries.values(),key=lambda r:(r["created_at"],r["kind"],r["run_id"],r["run_attempt"]))[-1000:]
    import io
    buf=io.StringIO(newline="")
    writer=csv.DictWriter(buf,fieldnames=FIELDS,extrasaction="ignore",lineterminator="\n")
    writer.writeheader()
    for r in rows:
        writer.writerow(dict(r,months=json.dumps(r["months"]),split_days=json.dumps(r["split_days"])))
    atomic(path,buf.getvalue())
    return rows

# Self-contained accessible SVGs: no scripts, external fonts, links, or raw feed data.
BG="#101827"; PANEL="#182437"; BORDER="#34435a"; FG="#edf3fa"; MUTED="#a9bbd2"
BLUE="#71a9ff"; TEAL="#57d6c5"; GOLD="#f7c873"; RED="#ff9292"
def esc(v): return html.escape(str(v),quote=True)
def text(x,y,s,size=15,color=FG,weight=400,anchor="start"):
    return f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color}" text-anchor="{anchor}">{esc(s)}</text>'
def rect(x,y,w,h,fill=PANEL,stroke="none",rx=8):
    return f'<rect x="{x}" y="{y}" width="{max(0,w)}" height="{max(0,h)}" rx="{rx}" fill="{fill}" stroke="{stroke}"/>'
def line(x1,y1,x2,y2,color=BORDER):
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}"/>'
def svg(title,desc,parts,height,mode):
    foot=("Source: Binance Vision | CC BY-NC-SA 4.0 | aggregate non-commercial research"
          if mode=="historical" else "Seeded synthetic data | engineering validation only")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 860 {height}" width="860" height="{height}" role="img" aria-labelledby="t d">'
            f'<title id="t">{esc(title)}</title><desc id="d">{esc(desc)}</desc>'
            f'<g font-family="system-ui, sans-serif">{rect(0,0,860,height,BG,rx=14)}'
            + "".join(parts)+text(24,height-18,foot,11,MUTED)+"</g></svg>\n")

def header(r,title,sub):
    return [text(24,35,title,23,FG,700),text(24,59,sub,13,MUTED),
            text(836,35,r["workflow_outcome"].upper(),13,TEAL if r["workflow_outcome"]=="success" else GOLD,700,"end")]

def summary(r):
    p=header(r,"FFTF | "+r["kind"].title()+" overview",r["created_at"][:19].replace("T"," ")+" UTC")
    labels=[("Eligible assets","eligible_assets",TEAL),("Minute samples","sample_count",BLUE),
            ("Hypotheses tested","tested_hypotheses",BLUE),("Spectral rows","spectral_rows",BLUE),
            ("Training-selected","training_selected_count",GOLD),("Holdout survivors","candidate_count",TEAL)]
    for i,(label,k,c) in enumerate(labels):
        x=24+(i%3)*275;y=82+(i//3)*102
        p.extend([rect(x,y,263,90,PANEL,BORDER),text(x+15,y+25,label,14,MUTED),
                  text(x+15,y+63,count(r[k]),27 if r[k] is not None else 18,c,700)])
    p.append(text(24,294,"Survivors are historical research candidates, not verified profits.",13,MUTED))
    return svg("Research summary", "Six aggregate metric cards, including holdout survivors.",p,335,r["kind"])

def coverage(r):
    p=header(r,"Data coverage & chronological split","Eligible assets versus target; days used for each partition.")
    target,eligible=r["target_assets"],r["eligible_assets"]
    p += [text(24,99,"Asset coverage",15,FG,600),rect(24,112,812,28,BORDER)]
    if target and eligible is not None and eligible<=target:
        frac=eligible/target
        if frac: p.append(rect(24,112,812*frac,28,TEAL,rx=5))
        p.append(text(24,163,f"{eligible:,} / {target:,} assets | {frac:.1%} coverage",16,FG,600))
    else:
        p.append(text(24,163,"Coverage unavailable or incomplete metadata",15,MUTED))
    p.append(text(24,205,"Train / validation / test days",15,FG,600))
    split=r["split_days"]
    if len(split)==3 and sum(split):
        x=24
        for label,n,c in zip(("Train","Validation","Test"),split,(BLUE,GOLD,TEAL)):
            w=812*n/sum(split)
            if w: p.append(rect(x,219,w,28,c,rx=0))
            x+=w
        for i,(label,n,c) in enumerate(zip(("Train","Validation","Test"),split,(BLUE,GOLD,TEAL))):
            p.extend([rect(24+i*275,265,12,12,c,rx=2),text(44+i*275,276,f"{label}: {n} days",15)])
    else:
        p.append(text(24,245,"Split-day metadata unavailable for this run.",15,MUTED))
    return svg("Data coverage", "Asset coverage and chronological data split.",p,320,r["kind"])

def funnel(r):
    p=header(r,"Research validation funnel","Absolute counts | bars share the tested-hypothesis scale.")
    stages=[("Tested hypotheses","tested_hypotheses",BLUE),("Significant in training (BY)","significant_hypotheses",BLUE),
            ("Selected pair/lag models","training_selected_count",GOLD),("Survived validation + holdout","candidate_count",TEAL)]
    base=r["tested_hypotheses"]
    for i,(label,k,c) in enumerate(stages):
        y=93+i*62;n=r[k]
        p.extend([text(24,y,label,14),text(836,y,count(n),17,c,700,"end"),rect(24,y+12,812,15,BORDER,rx=3)])
        if base and n is not None and n>0:
            p.append(rect(24,y+12,812*min(n/base,1),15,c,rx=2))
    p.append(text(24,340,"Statistical significance alone does not imply executable or profitable trades.",13,MUTED))
    return svg("Validation funnel","Counts from initial hypotheses to out-of-sample research survivors.",p,385,r["kind"])

def history_chart(r,history):
    records=[x for x in history if x["kind"]==r["kind"]][-30:]
    p=header(r,"Run history | "+r["kind"].title(),f"Last {len(records)} recorded runs; equally spaced executions, not market time.")
    metrics=[("Eligible assets","eligible_assets",TEAL),("Hypotheses tested","tested_hypotheses",BLUE),
             ("Holdout survivors","candidate_count",GOLD)]
    for j,(label,k,c) in enumerate(metrics):
        y=82+j*124
        p.extend([rect(24,y,812,114,PANEL,BORDER),text(39,y+23,label,14,FG,600)])
        valid=[(i,v[k]) for i,v in enumerate(records) if v[k] is not None and v["workflow_outcome"]=="success"]
        if not valid:
            p.append(text(39,y+67,"No successful observations yet",14,MUTED));continue
        maxv=max(1,max(v for _,v in valid))
        p.extend([text(826,y+23,count(valid[-1][1]),15,c,700,"end"),line(58,y+88,808,y+88),
                  text(53,y+46,count(maxv),10,MUTED,400,"end"),text(53,y+92,"0",10,MUTED,400,"end")])
        def pos(i,v):return (58+750*i/max(1,len(records)-1),y+88-46*v/maxv)
        for (i,v),(ii,vv) in zip(valid,valid[1:]):
            if ii==i+1:
                x1,y1=pos(i,v);x2,y2=pos(ii,vv);p.append(line(x1,y1,x2,y2,c))
        for i,v in valid:
            x,yy=pos(i,v);p.append(f'<circle cx="{x}" cy="{yy}" r="4" fill="{c}"/>')
        p.append(text(39,y+107,records[0]["created_at"][:10],10,MUTED))
        p.append(text(826,y+107,records[-1]["created_at"][:10],10,MUTED,400,"end"))
    p.append(text(24,471,"One observation is a baseline, not a trend. Failed runs appear in the history table.",12,MUTED))
    return svg("Run history","Separate metric timelines for successful runs, with gaps at failures.",p,512,r["kind"])

def run_link(r):
    if r["run_id"]:
        return f'[{r["run_id"]}](https://github.com/Z23599848/fftf/actions/runs/{r["run_id"]})'
    return "Legacy record"

def markdown(r,history):
    rows=[f'# FFTF — {r["kind"].title()} report',"",
          f'**Analysis status:** {r["workflow_outcome"]}  ',
          f'**Recorded:** {r["created_at"]}  ',f'**Actions run:** {run_link(r)}  ']
    if r["months"]: rows.append("**Archive months:** "+", ".join(r["months"])+"  ")
    rows += ["",f'> {r["warning"]}',"",
             f'![{r["kind"]} overview](charts/{r["kind"]}-summary.svg)',"",
             f'![Coverage and time split](charts/{r["kind"]}-coverage.svg)',"",
             f'![Validation funnel](charts/{r["kind"]}-funnel.svg)',"",
             f'![Run history](charts/{r["kind"]}-history.svg)',"",
             "## Accessible metrics","","| Metric | Value |","|---|---:|"]
    rows += [f'| {k.replace("_"," ").title()} | {count(r[k])} |' for k in COUNTS]
    rows += ["","## Candidate outcome",""]
    c=r["candidate_count"]
    rows.append("No research candidates survived the configured validation." if c==0 else
                f"{c:,} research candidate(s) survived the configured validation." if c is not None else
                "Candidate outcome unavailable for this run.")
    rows += ["","## Recent runs","","| UTC | Run | Status | Assets | Hypotheses | Survivors |","|---|---|---|---:|---:|---:|"]
    for h in reversed([x for x in history if x["kind"]==r["kind"]][-10:]):
        rows.append(f'| {h["created_at"][:19].replace("T"," ")} | {run_link(h)} | {h["workflow_outcome"]} | {count(h["eligible_assets"])} | {count(h["tested_hypotheses"])} | {count(h["candidate_count"])} |')
    rows += ["","[Full run history (CSV)](history.csv)","",
             "Historical data: [Binance Vision](https://data.binance.vision/), [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Aggregate non-commercial results only." if r["kind"]=="historical" else "Synthetic data are generated locally; do not interpret the control result as market evidence.",
             "", "Missing metrics are shown as unavailable, not zero. Repeated runs may use identical historical data. No asset-level signals are published.",""]
    return "\n".join(rows)

def update_readme(root,records):
    lines=["## Live research dashboard","","Automatically regenerated after each research attempt. Historical and synthetic data are deliberately separate.",""]
    for mode in MODES:
        r=records.get(mode)
        if r is None: continue
        target="latest" if mode=="historical" else "synthetic"
        lines += [f'### {mode.title()} — {r["workflow_outcome"]}',"",
                  f'Updated: {r["created_at"][:19].replace("T"," ")} UTC · [Full report](public-research/{target}.md) · Run {run_link(r)}',"",
                  f'![{mode} KPI summary](public-research/charts/{mode}-summary.svg)',"",
                  f'![{mode} validation funnel](public-research/charts/{mode}-funnel.svg)',""]
    lines += ["[All run history (CSV)](public-research/history.csv) · [Data policy](DATA_POLICY.md)","",
              "Historical charts and reports: Binance Vision, CC BY-NC-SA 4.0; aggregate non-commercial research. No proven trading profit.",""]
    block=START+"\n"+"\n".join(lines)+END
    path=root/"README.md"
    old=path.read_text(encoding="utf-8")
    if START in old or END in old:
        if old.count(START)!=1 or old.count(END)!=1 or old.index(START)>old.index(END):
            raise ValueError("Invalid README report markers")
        new=old[:old.index(START)]+block+old[old.index(END)+len(END):]
    else:
        cut=old.find("\n## ")
        new=(old[:cut]+"\n\n"+block+"\n"+old[cut:]) if cut>=0 else old.rstrip()+"\n\n"+block+"\n"
    atomic(path,new)

def render(root, mode=None, raw=None, outcome=None, run_id=None, attempt=None):
    root=Path(root); dest=root/"public-research"
    records={}
    for m,path in (("historical",dest/"latest.json"),("synthetic",dest/"synthetic.json")):
        prior=read(path)
        if prior is None and m=="synthetic":
            prior=read(root/"results/synthetic-summary.json")
        if prior is not None:
            records[m]=sanitize(prior,m)
    seed=list(records.values())
    if mode:
        records[mode]=sanitize(raw or {},mode,outcome,run_id,attempt)
    rows=update_history(dest/"history.csv",seed+list(records.values()))
    for m,r in records.items():
        target="latest" if m=="historical" else "synthetic"
        save_json(dest/(target+".json"),r)
        if m=="synthetic": save_json(root/"results/synthetic-summary.json",r)
        for name,fn in (("summary",summary),("coverage",coverage),("funnel",funnel)):
            atomic(dest/"charts"/f"{m}-{name}.svg",fn(r))
        atomic(dest/"charts"/f"{m}-history.svg",history_chart(r,rows))
        atomic(dest/(target+".md"),markdown(r,rows))
    update_readme(root,records)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--root",type=Path,default=Path("."))
    ap.add_argument("--mode",choices=MODES)
    ap.add_argument("--input",type=Path)
    ap.add_argument("--outcome",choices=sorted(OUTCOMES))
    ap.add_argument("--run-id")
    ap.add_argument("--attempt")
    a=ap.parse_args()
    if a.mode and not a.outcome:
        ap.error("--mode requires --outcome")
    raw=read(a.input) if a.input else None
    render(a.root,a.mode,raw,a.outcome,a.run_id,a.attempt)

if __name__=="__main__":
    main()
