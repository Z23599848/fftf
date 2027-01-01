"""Gap-safe Welch spectra; pairwise long-form tensor representation."""
from itertools import combinations
import numpy as np
import pandas as pd
from scipy.signal import detrend, get_window


def spectra(prices, nperseg=256):
    returns = np.log(prices).diff().to_numpy()
    window = get_window("hann", nperseg)
    freq = np.fft.rfftfreq(nperseg, d=1.)
    for i, j in combinations(range(returns.shape[1]), 2):
        xx, yy, xy = [], [], []
        for k in range(0, len(returns)-nperseg+1, nperseg//2):
            a, b = returns[k:k+nperseg, [i, j]].T
            if not (np.isfinite(a).all() and np.isfinite(b).all()):
                continue
            x = np.fft.rfft(detrend(a, type="constant")*window)
            y = np.fft.rfft(detrend(b, type="constant")*window)
            xx.append(abs(x)**2)
            yy.append(abs(y)**2)
            xy.append(x.conj()*y)
        if len(xy) < 4:
            continue
        # Welch averaged cross periodograms; one-sided power density.
        cross = np.mean(xy, axis=0) / np.sum(window**2)
        power_a = np.mean(xx, axis=0) / np.sum(window**2)
        power_b = np.mean(yy, axis=0) / np.sum(window**2)
        factor = np.full(len(freq), 2.)
        factor[0] = 1.
        if nperseg % 2 == 0:
            factor[-1] = 1.
        cross *= factor
        power_a *= factor
        power_b *= factor
        denom = power_a*power_b
        coh = np.divide(abs(cross)**2, denom, out=np.zeros_like(denom), where=denom>0)
        phase = np.angle(cross)
        for k in range(1, len(freq)):
            if denom[k] <= 0:
                continue
            yield dict(leader=prices.columns[i], follower=prices.columns[j],
                       frequency_cycles_per_minute=float(freq[k]),
                       coherence=float(np.clip(coh[k],0,1)),
                       phase_radians=float(phase[k]),
                       cross_power=float(abs(cross[k])),
                       delay_minutes=float(-phase[k]/(2*np.pi*freq[k])),
                       segments=len(xy))
