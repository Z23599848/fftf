"""Chronological pair/lag screening and frozen out-of-sample paper evaluation."""
from itertools import permutations
import numpy as np
import pandas as pd
from scipy.stats import ttest_1samp


def day_blocks(prices):
    # UTC days are fixed 24-hour research blocks, not compressed trading time.
    # Each minute is labeled at bar end: midnight belongs to the preceding UTC day.
    keys=(prices.index-pd.Timedelta(nanoseconds=1)).floor("D")
    return [v for _, v in prices.groupby(keys) if len(v)==1440 and v.index.is_unique
            and (v.index[1:]-v.index[:-1]==pd.Timedelta(minutes=1)).all()]


def daily_observations(day, a, b, lag):
    x, y = np.log(day[[a,b]].to_numpy()).T
    # Signal: A return ending at t. Enter B at t+1 close, exit at t+lag close.
    # Fixed non-overlap grid; reject a trade if ANY minute in the path is missing.
    t = np.arange(1, len(day)-lag, lag)
    # Prefix sums reject missing observations without per-trade Python loops.
    missing=np.r_[0,np.cumsum(~np.isfinite(y))]
    good=np.isfinite(x[t-1]) & np.isfinite(x[t]) & (missing[t+lag+1]-missing[t-1]==0)
    t = t[good]
    return x[t]-x[t-1], y[t+lag]-y[t+1], y[t]-y[t-1]


def day_stats(days, a, b, lag, min_samples):
    out = []
    for day in days:
        x, y, own = daily_observations(day,a,b,lag)
        if len(x)<min_samples or np.std(x)==0 or np.std(y)==0:
            continue
        out.append((float(np.corrcoef(x,y)[0,1]),x,y,own))
    return out


def by_adjust(p):
    # Benjamini-Yekutieli, conservative under arbitrary dependence.
    p=np.asarray(p,dtype=float)
    if not len(p):
        return p
    order=np.argsort(p)
    m=len(p)
    q=p[order]*m*np.sum(1/np.arange(1,m+1))/np.arange(1,m+1)
    result=np.empty(m)
    result[order]=np.minimum(1,np.minimum.accumulate(q[::-1])[::-1])
    return result


def summarize(stats, sign, cost):
    daily, baseline, momentum, hits, counts = [], [], [], [], []
    for _, x,y,own in stats:
        positions=sign*np.sign(x)
        active=positions!=0
        if not active.any():
            continue
        # Gross simple-return P&L: unit-notional long/short; cost per round trip.
        r=np.expm1(y)
        pnl=positions*r-cost*active
        daily.append(float(pnl.sum()))
        baseline.append(float((r-cost).sum()))
        own_pos=np.sign(own)
        momentum.append(float((own_pos*r-cost*(own_pos!=0)).sum()))
        hits.append(int((positions[active]*r[active]>0).sum()))
        counts.append(int(active.sum()))
    if not counts:
        return None
    curve=np.r_[0,np.cumsum(daily)]
    return dict(days=len(counts),trades=sum(counts),hit_rate=sum(hits)/sum(counts),
                mean_net_bps=1e4*sum(daily)/sum(counts),
                fixed_notional_net_return=sum(daily),
                positive_day_fraction=float(np.mean(np.array(daily)>0)),
                max_fixed_notional_drawdown=float(np.max(np.maximum.accumulate(curve)-curve)),
                baseline_long_net=sum(baseline),baseline_own_momentum_net=sum(momentum))


def run_discovery(prices, cfg):
    days=day_blocks(prices)
    n=len(days)
    a,b=int(.6*n),int(.8*n)
    train,validation,test=days[:a],days[a:b],days[b:]
    min_days=cfg["min_days_per_split"]
    if min(len(train),len(validation),len(test))<min_days:
        return {"status":"insufficient_history","days":n,"candidates":[],"hypotheses":[]}
    rows=[]
    for leader,follower in permutations(prices.columns,2):
        for lag in cfg["lag_minutes"]:
            # Long lags have fewer non-overlapping observations; scale minimum.
            minimum=min(cfg["min_samples_per_day"],max(15,720//lag))
            tr=day_stats(train,leader,follower,lag,minimum)
            corr=np.array([s[0] for s in tr])
            if len(corr)<min_days:
                p,mean,stability=1.,0.,0.
            else:
                mean=float(corr.mean())
                p=float(ttest_1samp(corr,0).pvalue)
                if not np.isfinite(p):
                    p=1.
                stability=float(np.mean(np.sign(corr)==np.sign(mean)))
            rows.append(dict(leader=leader,follower=follower,lag=lag,
                             mean_daily_correlation=mean,p=p,stability=stability,
                             training_days=len(tr),min_samples=minimum))
    for row,q in zip(rows,by_adjust([r["p"] for r in rows])):
        row["q"]=float(q)
    selected={}
    for row in rows:
        if row["q"]>cfg["max_q"] or row["stability"]<cfg["min_train_direction_fraction"]:
            continue
        key=(row["leader"],row["follower"])
        if key not in selected or row["q"]<selected[key]["q"]:
            selected[key]=row
    results=[]
    cost=cfg["round_trip_bps"]/10000
    for r in selected.values():
        sign=int(np.sign(r["mean_daily_correlation"]))
        def score(blocks):
            return summarize(day_stats(blocks,r["leader"],r["follower"],
                                       r["lag"],r["min_samples"]),sign,cost)
        val=score(validation)
        passed=bool(val and val["days"]>=min_days and val["mean_net_bps"]>0
                    and val["positive_day_fraction"]>=.6
                    and val["fixed_notional_net_return"]>max(0,val["baseline_long_net"],
                                                            val["baseline_own_momentum_net"]))
        # Test results never tune the selected lag or direction.
        tst=score(test) if passed else None
        survives=bool(tst and tst["days"]>=min_days and tst["mean_net_bps"]>0
                      and tst["positive_day_fraction"]>=.6
                      and tst["fixed_notional_net_return"]>max(0,tst["baseline_long_net"],
                                                              tst["baseline_own_momentum_net"]))
        results.append(dict(**r,direction=sign,validation=val,test=tst,
                            status="research_candidate" if survives else "rejected"))
    return dict(status="complete",days=n,split_days=[len(train),len(validation),len(test)],
                hypotheses=rows,candidates=results)
