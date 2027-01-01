"""Public Binance spot monthly kline archives. Read-only; no keys or orders."""
import concurrent.futures as cf
import hashlib
import io
import re
import urllib.request
import zipfile
import pandas as pd
from market_data import canonical

BASE="https://data.binance.vision/data/spot/monthly/klines"
SYMBOLS=("BTCUSDT","ETHUSDT","SOLUSDT","XRPUSDT","BNBUSDT","ADAUSDT")

def get(url,limit):
    req=urllib.request.Request(url,headers={"User-Agent":"SpectralMarketsResearch/0.2"})
    with urllib.request.urlopen(req,timeout=20) as r:
        value=r.read(limit+1)
    if len(value)>limit:
        raise ValueError("Archive response too large")
    return value

def decode_zip(blob,month):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        items=[x for x in z.infolist() if x.filename.endswith(".csv") and not x.is_dir()]
        if len(items)!=1 or items[0].file_size>32_000_000:
            raise ValueError("Unexpected archive contents")
        f=pd.read_csv(z.open(items[0]),header=None,usecols=[0,4])
    stamps=pd.to_numeric(f[0],errors="raise").astype("int64")
    # Spot archives use microseconds from 2025-01-01; older files use milliseconds.
    micro=stamps.abs()>=10**14
    if micro.any() and not micro.all():
        raise ValueError("Mixed timestamp units")
    ix=pd.to_datetime(stamps.to_numpy(),unit="us" if micro.all() else "ms",utc=True)
    start=pd.Timestamp(str(month),tz="UTC")
    end=start+pd.offsets.MonthBegin(1)
    if ((ix<start)|(ix>=end)).any() or ix.has_duplicates:
        raise ValueError("Invalid archive timestamps")
    return canonical(pd.Series(pd.to_numeric(f[4],errors="raise").to_numpy(),index=ix+pd.Timedelta(minutes=1)))

def fetch_month(symbol,month):
    if not re.fullmatch(r"[A-Z0-9]+",symbol) or not re.fullmatch(r"\d{4}-\d{2}",str(month)):
        raise ValueError("Invalid archive identifier")
    name=f"{symbol}-1m-{month}.zip"
    url=f"{BASE}/{symbol}/1m/{name}"
    blob=get(url,12_000_000)
    checksum=get(url+".CHECKSUM",4096).decode("ascii").split()[0].lower()
    if hashlib.sha256(blob).hexdigest()!=checksum:
        raise ValueError("SHA-256 mismatch")
    return decode_zip(blob,month)

def months_for(now):
    # Exclude most recent completed month: monthly files are not instantly published.
    last=now.tz_convert("UTC").tz_localize(None).to_period("M")-2
    return [str(last-i) for i in (2,1,0)]

def load_archive(symbols,months):
    start=pd.Timestamp(months[0],tz="UTC")
    end=pd.Timestamp(months[-1],tz="UTC")+pd.offsets.MonthBegin(1)
    grid=pd.date_range(start+pd.Timedelta(minutes=1),end,freq="min")
    chunks={s:[] for s in symbols}
    errors=[]
    with cf.ThreadPoolExecutor(max_workers=4) as pool:
        jobs={pool.submit(fetch_month,s,m):(s,m) for s in symbols for m in months}
        for future in cf.as_completed(jobs):
            s,m=jobs[future]
            try:
                chunks[s].append(future.result())
            except Exception as exc:
                errors.append(dict(asset=s,month=m,error_type=type(exc).__name__,detail=str(exc)[:160]))
    # Exclude incomplete monthly histories from discovery rather than cherry-pick periods.
    prices=pd.DataFrame(index=grid)
    coverage={}
    for s,parts in chunks.items():
        series=canonical(pd.concat(parts)).reindex(grid) if parts else pd.Series(index=grid,dtype=float)
        count=int(series.count())
        coverage[s]={"samples":count,"expected":len(grid),"months_received":len(parts),"eligible":len(parts)==len(months) and count>=.95*len(grid)}
        if coverage[s]["eligible"]:
            prices[s]=series
    return prices,coverage,errors

def load_universe(symbols,months,target=100,batch=10):
    """Bounded batches in fixed priority order, no performance-based selection."""
    prices=None
    coverage={}
    failures=[]
    for off in range(0,len(symbols),batch):
        if prices is not None and len(prices.columns)>=target:
            break
        p,c,e=load_archive(symbols[off:off+batch],months)
        coverage.update(c)
        failures.extend(e)
        prices=p if prices is None else pd.concat([prices,p],axis=1)
    if prices is None:
        raise ValueError("Empty universe")
    return prices.iloc[:,:target],coverage,failures
