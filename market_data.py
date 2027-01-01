"""Read-only historical candle adapter. All timestamps label bar END in UTC."""
from pathlib import Path
import time
import pandas as pd
import numpy as np


def canonical(series):
    s = pd.Series(series, dtype=float)
    s.index = pd.to_datetime(s.index, utc=True)
    if not (s.index == s.index.floor("min")).all():
        raise ValueError("Off-grid timestamp")
    s = s[~s.index.duplicated(keep="last")].sort_index()
    return s.where(np.isfinite(s) & (s > 0))


def fetch_day(symbol, start, end):
    import dukascopy_python as d
    from dukascopy_python import instruments
    # v7 expects instrument constants rather than display labels.
    key="I_"+symbol.replace("/","_").replace(".","_").replace("-","_")
    instrument=getattr(instruments,key,None)
    if instrument is None:
        raise ValueError("No documented instrument constant for "+symbol)
    rows = []
    for c in d.fetch_candles(instrument=instrument, interval=1,
                             time_unit=d.TimeUnit.MINUTE,
                             offer_side=d.OfferSide.BID,
                             start=start.to_pydatetime(), end=end.to_pydatetime(),
                             version=2):
        rows.append((c.timestamp, float(c.close), float(c.volume)))
    if not rows:
        return pd.Series([], index=pd.DatetimeIndex([], tz="UTC"), dtype=float)
    frame = pd.DataFrame(rows, columns=["timestamp", "close", "volume"])
    # Feed candle timestamps are start labels; only completed bars are usable.
    frame["timestamp"] = pd.to_datetime(frame.timestamp, utc=True) + pd.Timedelta(minutes=1)
    s = canonical(frame.set_index("timestamp").close.where(frame.set_index("timestamp").volume > 0))
    return s[(s.index > start) & (s.index <= end)]


def load_prices(symbols, start, end, cache, offline=False):
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    columns, failures = {}, []
    for symbol in symbols:
        chunks = []
        for day in pd.date_range(start.normalize(), end.normalize(), freq="D"):
            stop = min(day + pd.Timedelta(days=1), end)
            if stop <= day:
                continue
            path = cache / (symbol.replace("/", "_") + "_" + day.strftime("%Y%m%d") + ".csv")
            try:
                if path.exists() and (offline or stop == day + pd.Timedelta(days=1)):
                    s = canonical(pd.read_csv(path, index_col=0).iloc[:, 0])
                elif offline:
                    continue
                else:
                    for attempt in range(3):
                        try:
                            s = fetch_day(symbol, day, stop)
                            break
                        except Exception:
                            if attempt == 2:
                                raise
                            time.sleep(2 ** attempt)
                    if stop == day + pd.Timedelta(days=1) and len(s):
                        tmp = path.with_suffix(".tmp")
                        s.rename("close").to_csv(tmp)
                        tmp.replace(path)
                    time.sleep(0.3)
                chunks.append(s)
            except Exception as exc:
                failures.append({"symbol": symbol, "date": str(day.date()),
                                 "error": type(exc).__name__})
                # Stop repeated requests to a failing provider/instrument.
                break
        if chunks:
            columns[symbol] = canonical(pd.concat(chunks))
    grid = pd.date_range(start + pd.Timedelta(minutes=1), end, freq="min")
    return pd.DataFrame(columns, index=grid), failures


def load_csv(path):
    frame = pd.read_csv(path, index_col=0)
    cols = {str(k): canonical(frame[k]) for k in frame}
    if not cols:
        raise ValueError("No assets")
    return pd.DataFrame(cols).sort_index().asfreq("min")
