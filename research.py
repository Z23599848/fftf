"""Run a bounded historical experiment; local results are not published by default."""
import argparse,json
from pathlib import Path
from datetime import datetime,timezone
from archive_data import months_for,load_universe
from scale import discover_scaled
from spectral import spectra
from discover import day_blocks
import numpy as np
import pandas as pd

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--synthetic",action="store_true")
    ap.add_argument("--target",type=int,default=100)
    args=ap.parse_args()
    if not 2<=args.target<=100:
        ap.error("target must be 2..100")
    cfg=json.loads(Path("config.json").read_text())
    universe=json.loads(Path("universe.json").read_text())
    months=months_for(pd.Timestamp.now(tz="UTC"))
    if args.synthetic:
        rng=np.random.default_rng(42)
        n=60*1440
        ix=pd.date_range("2025-01-01T00:01:00",periods=n,freq="min",tz="UTC")
        r=rng.normal(0,.001,(n,args.target))
        # A001 follows A000 with five minutes delay. Others independent.
        r[5:,1]=r[:-5,0]+rng.normal(0,.00001,n-5)
        prices=pd.DataFrame(np.exp(np.cumsum(r,axis=0)),index=ix,columns=[f"A{i:03}" for i in range(args.target)])
        coverage={k:{"samples":n,"eligible":True} for k in prices}
        errors=[]
        cfg["round_trip_bps"]=1
    else:
        prices,coverage,errors=load_universe(universe["symbols"],months,args.target)
    result=discover_scaled(prices,cfg)
    blocks=day_blocks(prices)
    # Only the last snapshot: avoids materializing the dense time tensor.
    peaks={}
    rows=0
    for record in spectra(blocks[-1],cfg["segment_minutes"]) if blocks else []:
        rows+=1
        key=record["leader"]+"/"+record["follower"]
        if key not in peaks or record["coherence"]>peaks[key]["coherence"]:
            peaks[key]=record
    survivors=[r for r in result["candidates"] if r["status"]=="research_candidate"]
    out=Path("results");out.mkdir(exist_ok=True)
    actual=len(prices.columns)
    report=dict(kind="synthetic" if args.synthetic else "historical",created_at=datetime.now(timezone.utc).isoformat(),
                source="Seeded synthetic data" if args.synthetic else "Binance Vision (CC BY-NC-SA 4.0; see DATA_POLICY.md)",
                months=[] if args.synthetic else months,target_assets=args.target,eligible_assets=actual,
                complete_days=len(blocks), split_days=result.get("split_days",[]),
                training_selected_count=len(result["candidates"]),
                significant_hypotheses=sum(row["q"]<=cfg["max_q"] for row in result["hypotheses"]),
                sample_count=int(prices.count().sum()),coverage=coverage,errors=errors,
                tested_hypotheses=len(result["hypotheses"]),candidate_count=len(survivors),
                spectral_rows=rows,spectral_peaks=list(peaks.values()),
                discovery=result,warning="Research only, not evidence of achievable profits. Phase is descriptive.")
    path=out/("synthetic.json" if args.synthetic else "historical.json")
    path.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    technical=dict(kind=report["kind"],target_assets=args.target,eligible_assets=actual,
                   tested_hypotheses=report["tested_hypotheses"],status=result["status"],
                   spectral_rows=rows,coverage_errors=len(errors))
    if args.synthetic:
        technical["known_delay_recovered"]=any(r["leader"]=="A000" and r["follower"]=="A001" and r["status"]=="research_candidate" for r in survivors)
    print(json.dumps(technical),flush=True)
    if args.synthetic and not technical["known_delay_recovered"]:
        return 1
    return 0 if actual==args.target and result["status"]=="complete" else 2

if __name__=="__main__":
    raise SystemExit(main())
