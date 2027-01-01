"""Batched exact pairwise daily correlations, followed by frozen holdouts."""
import numpy as np
from scipy.stats import t as student_t
from discover import day_blocks,day_stats,by_adjust,summarize

def correlation_matrix(day, lag, minimum):
    z=np.log(day.to_numpy(dtype=float))
    ix=np.arange(1,len(z)-lag,lag)
    x=z[ix]-z[ix-1]
    y=z[ix+lag]-z[ix+1]
    missing=np.vstack([np.zeros((1,z.shape[1]),dtype=int),np.cumsum(~np.isfinite(z),axis=0)])
    valid_y=(missing[ix+lag+1]-missing[ix-1]==0)
    valid_x=np.isfinite(x)
    valid_y &= np.isfinite(y)
    a=np.where(valid_x,x,0.)
    b=np.where(valid_y,y,0.)
    u=valid_x.astype(float)
    v=valid_y.astype(float)
    n=u.T@v
    n_safe=np.maximum(n,1)
    sx=a.T@v
    sy=u.T@b
    sxx=(a*a).T@v
    syy=u.T@(b*b)
    sxy=a.T@b
    vx=sxx-sx*sx/n_safe
    vy=syy-sy*sy/n_safe
    denom=np.sqrt(np.maximum(vx,0)*np.maximum(vy,0))
    corr=np.full(n.shape,np.nan)
    np.divide(sxy-sx*sy/n_safe,denom,out=corr,where=(n>=minimum)&(denom>0))
    return np.clip(corr,-1,1)

def discover_scaled(prices,cfg):
    days=day_blocks(prices)
    n=len(days); a,b=int(.6*n),int(.8*n)
    train,val,test=days[:a],days[a:b],days[b:]
    minimum_days=cfg["min_days_per_split"]
    if min(len(train),len(val),len(test))<minimum_days or len(prices.columns)<2:
        return dict(status="insufficient_history_or_assets",days=n,hypotheses=[],candidates=[])
    names=list(prices.columns); size=len(names)
    i,j=np.where(~np.eye(size,dtype=bool))
    rows=[]
    for lag in cfg["lag_minutes"]:
        minimum=min(cfg["min_samples_per_day"],max(15,720//lag))
        corr=np.stack([correlation_matrix(day,lag,minimum)[i,j] for day in train])
        finite=np.isfinite(corr); counts=finite.sum(axis=0)
        safe=np.maximum(counts,1)
        mean=np.nansum(corr,axis=0)/safe
        ss=np.nansum((corr-mean)**2,axis=0)
        se=np.sqrt(ss/np.maximum(counts-1,1)/safe)
        stat=np.divide(mean,se,out=np.zeros_like(mean),where=se>0)
        p=2*student_t.sf(abs(stat),np.maximum(counts-1,1))
        p=np.where((counts>=minimum_days)&(se>0)&np.isfinite(p),p,1.)
        stability=((np.sign(corr)==np.sign(mean))&finite).sum(axis=0)/safe
        for k in range(len(i)):
            rows.append(dict(leader=names[i[k]],follower=names[j[k]],lag=int(lag),
                             mean_daily_correlation=float(mean[k]),p=float(p[k]),stability=float(stability[k]),
                             training_days=int(counts[k]),min_samples=int(minimum)))
    for row,q in zip(rows,by_adjust([r["p"] for r in rows])):
        row["q"]=float(q)
    selected={}
    for row in rows:
        if row["q"]>cfg["max_q"] or row["stability"]<cfg["min_train_direction_fraction"]:
            continue
        key=(row["leader"],row["follower"])
        if key not in selected or row["q"]<selected[key]["q"]:
            selected[key]=row
    cost=cfg["round_trip_bps"]/10000
    def passes(s):
        return bool(s and s["days"]>=minimum_days and s["mean_net_bps"]>0
                    and s["positive_day_fraction"]>=.6
                    and s["fixed_notional_net_return"]>max(0,s["baseline_long_net"],s["baseline_own_momentum_net"]))
    candidates=[]
    for r in selected.values():
        sign=int(np.sign(r["mean_daily_correlation"]))
        def score(blocks):
            return summarize(day_stats(blocks,r["leader"],r["follower"],r["lag"],r["min_samples"]),sign,cost)
        v=score(val); t=score(test) if passes(v) else None
        candidates.append(dict(**r,direction=sign,validation=v,test=t,
                               status="research_candidate" if passes(t) else "rejected"))
    return dict(status="complete",days=n,split_days=[len(train),len(val),len(test)],hypotheses=rows,candidates=candidates)
