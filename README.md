# FFTF — Financial Frequency Research

Research-only Python framework for cross-asset lead–lag discovery. No live orders, account access, paid API or guarantee of profit.


<!-- AUTO-REPORT:START -->
## Live research dashboard

Automatically regenerated after each research attempt. Historical and synthetic data are deliberately separate.

### Historical — success

Updated: 2027-01-01 19:46:42 UTC · [Full report](public-research/latest.md) · Run [53189830698](https://github.com/Z23599848/fftf/actions/runs/53189830698)

![historical KPI summary](public-research/charts/historical-summary.svg)

![historical validation funnel](public-research/charts/historical-funnel.svg)

### Synthetic — success

Updated: 2027-01-01 19:44:41 UTC · [Full report](public-research/synthetic.md) · Run [53189830687](https://github.com/Z23599848/fftf/actions/runs/53189830687)

![synthetic KPI summary](public-research/charts/synthetic-summary.svg)

![synthetic validation funnel](public-research/charts/synthetic-funnel.svg)

[All run history (CSV)](public-research/history.csv) · [Data policy](DATA_POLICY.md)

Historical charts and reports: Binance Vision, CC BY-NC-SA 4.0; aggregate non-commercial research. No proven trading profit.
<!-- AUTO-REPORT:END -->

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
CI runs one bounded synthetic 100-asset test on the initial migration branch and on public main pushes, plus daily 04:23 UTC when public. Standard public GitHub-hosted Linux runners are normally free; usage limits still apply. The separate historical workflow runs the non-commercial public benchmark and publishes aggregate statistics only. results/synthetic-summary.json may be committed by the workflow; it contains only synthetic technical outcomes, no actual market results. No secrets or artifacts required.

## References
- https://github.com/binance/binance-public-data
- https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.coherence.html
- https://doi.org/10.1007/s42081-021-00106-2
- https://doi.org/10.1137/18M1166079
- https://docs.github.com/en/actions/concepts/billing-and-usage

## Public historical benchmark

`historical.yml` runs a one-off public benchmark on workflow changes, monthly (12th at 04:23 UTC), or by manual dispatch. Only public repositories on main can run; set Actions repository variable `FFTF_PUBLIC_BENCHMARK_DISABLED=true` to stop. The public benchmark is a non-commercial open-source data science evaluation under Binance Vision terms; it must not be repurposed to publish proprietary trading research or monetized signals. No raw prices, asset-level forecasts, model parameters, or private results are published. Only aggregate counts in `public-research/latest.json` are committed under CC BY-NC-SA 4.0 with attribution. Historical archives have publication lag; monthly refresh avoids needless downloads of unchanged data. The synthetic job runs daily and on code changes. No live orders. A complete 100-asset archive run must be verified by its workflow result.

## Automated visual reports

Both workflows regenerate the marked dashboard above, their own Markdown and SVG views, and a shared `public-research/history.csv` (latest 1,000 run attempts). Historical report: `public-research/latest.md`; synthetic report: `public-research/synthetic.md`. Summary, coverage, validation funnel and separate-mode run history charts use self-contained SVGs. Failed attempts show missing metrics as unavailable rather than zero. Only explicitly allowlisted aggregate metrics are published; no individual asset signals. Rebuild from existing summaries using `python scripts/render_report.py`.
