"""
DASC 690 - event study of three-strikes laws (run build_policy_panel.py first).




"""
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

try:
    import statsmodels.api as sm
    import statsmodels.formula.api as smf
except ImportError:
    raise SystemExit("Run:  pip install statsmodels   (in Spyder: %pip install statsmodels)")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

warnings.filterwarnings("ignore", message="invalid value encountered in sqrt")  # unused dummy columns
PANEL = Path("output/policy_panel.csv")
OUTDIR = Path("output/event_study")
SAMPLE = (1983, 2005)      # calendar years used; avoids the 2013 rape change and 2021 reporting break
KMIN, KMAX = -8, 10        # event-time window kept for treated states (controls keep all years)
OUTCOMES = {"murder_rate": "Murder", "violent_ex_rape_rate": "Violent crime (excluding rape)",
            "robbery_rate": "Robbery", "aggravated_assault_rate": "Aggravated assault"}
CONTROLS = ["unemployment_rate", "income_per_capita"]
SPECS = {"baseline": {}, "weighted": {"weighted": True}, "region_year": {"region_year": True}, "controls": {"controls": True},
         "drop_CA": {"drop": ["CA"]}, "drop_CA_WA": {"drop": ["CA", "WA"]}}


def ev_name(k):
    return f"ev_{'m' if k < 0 else 'p'}{abs(k)}"


def prepare(df, drop=()):
    d = df[df["year"].between(*SAMPLE) & ~df["state"].isin(drop)].copy()
    d = d[d["event_time"].isna() | d["event_time"].between(KMIN, KMAX)]  # keep controls + treated in window
    d["region_year"] = d["region"] + "_" + d["year"].astype(str)
    return d


def fit(d, outcome, region_year=False, controls=False, weighted=False, pooled=False):
    if pooled:
        d["post_win"] = (d["event_time"] >= 0).astype(int)   # 0 for never-treated (NaN compares False)
        ks, terms = [], ["post_win"]
    else:
        ks = [k for k in range(KMIN, KMAX + 1) if k != -1]
        for k in ks:
            d[ev_name(k)] = (d["event_time"] == k).astype(int)
        terms = [ev_name(k) for k in ks]
    if controls:
        use = [c for c in CONTROLS if c in d.columns and d[c].notna().all()]
        if not use:
            return None, ks, "no complete control data"
        terms += use
    w = d["population"].astype(float) if weighted else np.ones(len(d))
    groups = {"groups": pd.factorize(d["state"])[0]}
    if region_year:
        # Full-rank design: region x year effects (no intercept) plus state effects, leaving out one
        # reference state per region (state effects inside a region would duplicate the region-year ones).
        ref = d.groupby("region")["state"].min().tolist()
        X = pd.concat([d[terms].astype(float), pd.get_dummies(d["state"]).drop(columns=ref).astype(float),
                       pd.get_dummies(d["region_year"]).astype(float)], axis=1)
        m = sm.WLS(np.log(d[outcome]), X, weights=w).fit(cov_type="cluster", cov_kwds=groups)
    else:
        m = smf.wls(f"np.log({outcome}) ~ " + " + ".join(terms) + " + C(state) + C(year)", data=d, weights=w).fit(
            cov_type="cluster", cov_kwds=groups)
    return m, ks, ""


def combo(m, weights):
    """Estimate and clustered SE of a linear combination of coefficients ({name: weight})."""
    v = pd.Series(0.0, index=m.params.index)
    for n, x in weights.items():
        v[n] += x
    v = v.values
    return float(v @ m.params.values), float(np.sqrt(v @ np.asarray(m.cov_params()) @ v))


def norm_weights(ks, post_range):
    """Mean of the post-period coefficients in post_range minus the mean of ALL pre-law years
    (k = -8..-1; the omitted k = -1 coefficient is 0). post_range=(k,k) gives a single year."""
    pre = list(range(KMIN, 0))
    w = {}
    for j in pre:
        if j != -1:
            w[ev_name(j)] = w.get(ev_name(j), 0) - 1 / len(pre)
    post = [k for k in ks if post_range[0] <= k <= post_range[1]]
    for k in post:
        w[ev_name(k)] = w.get(ev_name(k), 0) + 1 / len(post)
    return w


def main():
    if not PANEL.exists():
        raise SystemExit("Run build_policy_panel.py first.")
    OUTDIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(PANEL)
    coef_rows, sum_rows, fits = [], [], {}
    for spec, opt in SPECS.items():
        for y in OUTCOMES:
            d = prepare(df, opt.get("drop", ()))
            kw = dict(region_year=opt.get("region_year", False), controls=opt.get("controls", False),
                      weighted=opt.get("weighted", False))
            m, ks, why = fit(d, y, **kw)
            if m is None:
                print(f"  skipped {spec}/{y}: {why}")
                continue
            mp, _, _ = fit(d, y, pooled=True, **kw)
            pb, ps = float(mp.params["post_win"]), float(mp.bse["post_win"])
            pre = [ev_name(k) for k in ks if k < 0]
            p_pre = float(m.wald_test(", ".join(f"{n} = 0" for n in pre), scalar=True).pvalue)
            a1, s1 = combo(m, norm_weights(ks, (0, 4)))
            a2, s2 = combo(m, norm_weights(ks, (5, 10)))
            sum_rows.append({"spec": spec, "outcome": y, "pretrend_p": round(p_pre, 3),
                             "pooled_pct": round(pb * 100, 1), "pooled_se": round(ps * 100, 1),
                             "avg_k0_4_pct": round(a1 * 100, 1), "se_k0_4": round(s1 * 100, 1),
                             "avg_k5_10_pct": round(a2 * 100, 1), "se_k5_10": round(s2 * 100, 1),
                             "n_obs": int(m.nobs), "treated_states": int(d.loc[d['treated_ever'] == 1, 'state'].nunique())})
            for k in range(KMIN, KMAX + 1):
                if k == -1:
                    b, se = 0.0, 0.0
                else:
                    b, se = float(m.params[ev_name(k)]), float(m.bse[ev_name(k)])
                bn, sn = combo(m, norm_weights(ks, (k, k)))   # relative to the average of the pre-law years
                coef_rows.append({"spec": spec, "outcome": y, "k": k, "coef": b, "se": se,
                                  "coef_norm": bn, "se_norm": sn,
                                  "ci_low": bn - 1.96 * sn, "ci_high": bn + 1.96 * sn})
    coefs, summ = pd.DataFrame(coef_rows), pd.DataFrame(sum_rows)
    coefs.to_csv(OUTDIR / "event_study_coefficients.csv", index=False)
    summ.to_csv(OUTDIR / "event_study_summary.csv", index=False)

    # Charts: baseline, population-weighted, and region-by-year, all measured against the pre-law average
    styles = (("baseline", "#0B3C5D", -0.15, "-"), ("weighted", "#2E8B57", 0.0, "--"), ("region_year", "#C8553D", 0.15, "-"))
    for y, label in OUTCOMES.items():
        fig, ax = plt.subplots(figsize=(7, 4), dpi=150)
        for spec, color, off, ls in styles:
            c = coefs[(coefs["outcome"] == y) & (coefs["spec"] == spec)].sort_values("k")
            if c.empty:
                continue
            ax.errorbar(c["k"] + off, c["coef_norm"] * 100,
                        yerr=[(c["coef_norm"] - c["ci_low"]) * 100, (c["ci_high"] - c["coef_norm"]) * 100],
                        fmt="o", ls=ls, ms=3, lw=1.1, capsize=1.5, color=color, label=spec.replace("_", " "))
        ax.set_xticks(range(KMIN, KMAX + 1, 2))
        ax.axhline(0, color="#6B7280", lw=0.8); ax.axvline(-0.5, color="#6B7280", ls="--", lw=0.8)
        ax.set_xlabel("Years since law took effect"); ax.set_ylabel("% difference vs. comparison states\n(relative to average of pre-law years)", fontsize=8)
        ax.set_title(f"{label}: treated vs. comparison states", fontsize=11, loc="left"); ax.legend(frameon=False, fontsize=8)
        for s_ in ("top", "right"):
            ax.spines[s_].set_visible(False)
        fig.tight_layout(); fig.savefig(OUTDIR / f"event_study_{y}.png"); plt.close(fig)

    print("\n=== Summary (percent differences vs. comparison states, relative to the pre-law average;\n    pooled = single before/after estimate; pretrend_p < 0.05 = parallel-trends check FAILS) ===")
    print(summ.to_string(index=False))
    print(f"\nSaved results and charts to {OUTDIR}/")


if __name__ == "__main__":
    main()
