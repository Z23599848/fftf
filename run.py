"""One-shot and continuous no-order research runner."""
import argparse
import json
from pathlib import Path
import time
from datetime import datetime, timezone
import numpy as np
import pandas as pd
from market_data import load_prices, load_csv
from spectral import spectra
from discover import run_discovery, day_blocks


def atomic_json(path, payload):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload,indent=2,allow_nan=False))
    tmp.replace(path)


def run(cfg,args):
    end=pd.Timestamp.now(tz="UTC").floor("min")-pd.Timedelta(minutes=cfg["publication_buffer_minutes"])
    start=end.normalize()-pd.Timedelta(days=cfg["history_days"])
    if args.csv:
        prices=load_csv(args.csv)
        failures=[]
        end=prices.index.max()
    else:
        prices,failures=load_prices(cfg["symbols"],start,end,args.cache,args.offline)
    out=Path(args.output)
    out.mkdir(parents=True,exist_ok=True)
    result=run_discovery(prices,cfg)
    result.update(as_of=str(end),created_at=datetime.now(timezone.utc).isoformat(),
                  source="csv" if args.csv else "Dukascopy BID candles",
                  coverage={str(k):int(v) for k,v in prices.count().items()},
                  failures=failures,round_trip_bps=cfg["round_trip_bps"],
                  warning="Historical research only. No execution or proven future profitability.")
    atomic_json(out/"latest.json",result)
    # Long-form tensor: observation_time x asset_i x asset_j x frequency x features.
    # Historical windows and the most recent trailing 24h; no fill across closures.
    windows=day_blocks(prices)
    latest=prices.loc[(prices.index>end-pd.Timedelta(hours=24)) & (prices.index<=end)]
    if len(latest)==1440 and (not windows or latest.index[-1]!=windows[-1].index[-1]):
        windows.append(latest)
    tmp=out/"tensor.tmp"
    columns=["observation_time","leader","follower","frequency_cycles_per_minute",
             "coherence","phase_radians","cross_power","delay_minutes","segments"]
    import csv
    with tmp.open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=columns)
        writer.writeheader()
        for window in windows:
            for row in spectra(window,cfg["segment_minutes"]):
                writer.writerow(dict(observation_time=str(window.index[-1]),**row))
    tmp.replace(out/"tensor.csv")
    print(json.dumps({"status":result["status"],"assets":len(prices.columns),
                      "candidates":sum(x["status"]=="research_candidate" for x in result["candidates"]),
                      "provider_failures":len(failures)},flush=True))


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--config",default="config.json")
    p.add_argument("--cache",default="data")
    p.add_argument("--output",default="reports")
    p.add_argument("--csv",help="UTC bar-end timestamp index and one close column per asset")
    p.add_argument("--offline",action="store_true")
    p.add_argument("--loop",action="store_true")
    args=p.parse_args()
    cfg=json.loads(Path(args.config).read_text())
    if any(l<2 for l in cfg["lag_minutes"]) or cfg["round_trip_bps"]<0:
        p.error("lag must be >=2 and costs nonnegative")
    while True:
        try:
            run(cfg,args)
        except Exception as exc:
            if not args.loop:
                raise
            print("Run failed:",type(exc).__name__,flush=True)
        if not args.loop:
            break
        time.sleep(max(300,cfg["refresh_seconds"]))


if __name__=="__main__":
    main()
