import numpy as np
import pandas as pd
from spectral import spectra
from discover import daily_observations, by_adjust, run_discovery


def synthetic(days=80,lag=5):
    rng=np.random.default_rng(7)
    n=days*1440
    x=rng.normal(0,.004,n)
    y=np.r_[np.zeros(lag),x[:-lag]]+rng.normal(0,.0001,n)
    index=pd.date_range("2025-01-01T00:01:00",periods=n,freq="min",tz="UTC")
    return pd.DataFrame({"A":np.exp(np.cumsum(x)),"B":np.exp(np.cumsum(y))},index=index)


def test_phase_known_delay():
    rng=np.random.default_rng(3)
    x=rng.normal(0,.001,1440)
    y=np.r_[np.zeros(5),x[:-5]]
    idx=pd.date_range("2025-01-01T00:01:00",periods=len(x),freq="min",tz="UTC")
    p=pd.DataFrame({"A":np.exp(np.cumsum(x)),"B":np.exp(np.cumsum(y))},index=idx)
    rows=list(spectra(p))
    low=[r["delay_minutes"] for r in rows if .02<r["frequency_cycles_per_minute"]<.07]
    assert abs(np.median(low)-5)<.5


def test_gap_rejected():
    p=synthetic(1)
    n=len(daily_observations(p,"A","B",5)[0])
    p.iloc[10:100,1]=np.nan
    assert len(daily_observations(p,"A","B",5)[0])<n


def test_by_monotonic():
    q=by_adjust([.001,.02,.4])
    assert np.all(np.diff(q)>=0) and np.all(q>=[.001,.02,.4])


def test_positive_control():
    cfg=dict(lag_minutes=[3,5,10],min_days_per_split=10,min_samples_per_day=60,
             min_train_direction_fraction=.7,max_q=.05,round_trip_bps=1)
    r=run_discovery(synthetic(),cfg)
    assert any(c["leader"]=="A" and c["follower"]=="B" and c["status"]=="research_candidate"
               for c in r["candidates"])


def test_insufficient_data():
    assert run_discovery(synthetic(1),{"min_days_per_split":10})["status"]=="insufficient_history"

def test_archive_month_selection():
    from archive_data import months_for
    assert months_for(pd.Timestamp("2027-01-01",tz="UTC"))==["2026-09","2026-10","2026-11"]


def test_archive_decode_timestamp_and_checksum_format():
    import io, zipfile
    from archive_data import decode_zip
    epoch=pd.Timestamp("2026-09-01",tz="UTC").value//1000
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w") as z:
        z.writestr("sample.csv",f"{epoch},1,1,1,1.2,10\n{epoch+60000000},1,1,1,1.3,10\n")
    s=decode_zip(buf.getvalue(),"2026-09")
    assert s.index[0]==pd.Timestamp("2026-09-01T00:01:00Z") and len(s)==2


def test_independent_null_control():
    rng=np.random.default_rng(97)
    index=pd.date_range("2025-01-01T00:01:00",periods=80*1440,freq="min",tz="UTC")
    p=pd.DataFrame(np.exp(np.cumsum(rng.normal(0,.001,(len(index),3)),axis=0)),index=index,columns=list("ABC"))
    cfg=dict(lag_minutes=[3,5,10],min_days_per_split=10,min_samples_per_day=60,
             min_train_direction_fraction=.7,max_q=.05,round_trip_bps=20)
    r=run_discovery(p,cfg)
    assert not any(c["status"]=="research_candidate" for c in r["candidates"])

def test_scaled_pairwise_matches_reference_with_gaps():
    from scale import correlation_matrix
    p=synthetic(1)
    p["C"]=np.exp(np.cumsum(np.random.default_rng(9).normal(0,.001,len(p))))
    p.iloc[10:50,1]=np.nan
    for lag in (2,5,30):
        m=correlation_matrix(p,lag,10)
        for i,a in enumerate(p.columns):
            for j,b in enumerate(p.columns):
                x,y,_=daily_observations(p,a,b,lag) if a!=b else ([],[],[])
                if i!=j and len(x)>=10:
                    assert np.isclose(m[i,j],np.corrcoef(x,y)[0,1],atol=1e-10)

def test_universe_has_100_unique_symbols():
    import json
    from pathlib import Path
    u=json.loads(Path("universe.json").read_text())
    assert u["target"]==100 and len(set(u["symbols"]))>=100


def test_bar_end_day_blocks_include_midnight():
    from discover import day_blocks
    p=synthetic(2)
    blocks=day_blocks(p)
    assert len(blocks)==2
    assert blocks[0].index[0]==pd.Timestamp("2025-01-01T00:01:00Z")
    assert blocks[0].index[-1]==pd.Timestamp("2025-01-02T00:00:00Z")
    assert len(day_blocks(p.drop(p.index[20])))==1
