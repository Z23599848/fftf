# Trade — Spectral Markets

Research-only Python framework for cross-asset lead–lag discovery. No live orders, account access, paid API or guarantee of profit.

## Scope
- Target 100 distinct crypto spot USDT pairs from a fixed priority candidate universe. No assertion that every symbol is listed or available. Download 3 complete monthly 1-minute archives with SHA-256 validation, exclude incomplete histories, no gap filling; report fewer assets as incomplete.
- At 100 eligible assets: 4,950 unique spectral pairs, 9,900 directed relationships, 69,300 lag hypotheses (2,3,5,10,15,20,30 minutes), roughly 13 million samples for a 90-day period.
- Matrix multiplication computes exact pairwise daily correlations with pair-specific missing-data masks. Training only lag/sign selection, Benjamini–Yekutieli correction over tested hypotheses, chronological 60/20/20 split and cost-adjusted paper evaluation versus own momentum and long baseline. Daily t-tests remain approximate; dependence-aware resampling and prospective validation are required.
- Welch FFT/coherence/phase/cross-power/delay: latest 24-hour snapshot; phase is wrapped and not causal. Spectral features are exported separately, not yet inputs to a predictive model. Multi-leader ridge/VAR and GNN remain future work.
- Data source is public Binance Vision spot archives. Current terms restrict commercial use and public distribution of private trading research, see DATA_POLICY.md. Gold/forex not included in the 100 crypto target; the previous Dukascopy probe returned HTTP 403 and is not bypassed.

## Run
Python 3.11+, CPU. From repository root:
```sh
python -m pip install -r requirements.txt
python -m pytest -q
OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 python research.py --synthetic
# Only for authorised local research under provider terms:
OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 python research.py --target 100
```
Synthetic benchmark plants a known five-minute delay; all other assets are independent. Reports stay local in ignored results/; no real market data or outputs in git. A synthetic pass is not market evidence. For CSV/local data the migrated run.py is also available, but its original pairwise loop is not optimized for 100 assets.

## GitHub Actions
CI runs one bounded synthetic 100-asset test on the initial migration branch and on public main pushes, plus daily 04:23 UTC when public. Standard public GitHub-hosted Linux runners are normally free; usage limits still apply. No public real market-data job or output until lawful data publication/processing arrangements are established. Manual workflow dispatch on a public repository runs synthetic only. Results/synthetic-summary.json may be committed by the workflow; it contains only synthetic technical outcomes, no actual market results. No secrets or artifacts required.

## References
- https://github.com/binance/binance-public-data
- https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.coherence.html
- https://doi.org/10.1007/s42081-021-00106-2
- https://doi.org/10.1137/18M1166079
- https://docs.github.com/en/actions/concepts/billing-and-usage

## Optional licensed public historical research

The separate `historical.yml` workflow is scheduled monthly (12th at 04:23 UTC) and can be manually dispatched. It **does not run** unless the repository is public and the owner sets Actions repository variable `NONCOMMERCIAL_DATA_RESEARCH_APPROVED=true` after confirming the provider's terms and the strictly non-commercial publication purpose. It downloads only the archive data required for the experiment; no raw data, asset-level signals, fitted models, or private trading research are published. Only aggregate counts in `public-research/latest.json` are committed, with Binance Vision attribution and CC BY-NC-SA 4.0 licensing. Do not enable for commercial or private trading research; use authorised private infrastructure for that. Monthly archives are delayed, not a live feed. The actual 100-asset archive run still needs verification.
