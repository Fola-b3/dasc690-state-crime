"""
DASC 690 - did prison rates in three-strikes states diverge from comparison states after enactment?

"""
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import event_study as es

OUT = Path("output/prison"); OUT.mkdir(parents=True, exist_ok=True)
Y = "prison_rate_vera"
df = pd.read_csv(es.PANEL)
if Y not in df.columns or df[Y].isna().all():
    raise SystemExit("No prison_rate_vera in the policy panel. Put the Vera state file in data/policy_sources/drug_war/ and rerun build_policy_panel.py.")
SPECS = {"baseline": {}, "weighted": {"weighted": True}, "region_year": {"region_year": True},
         "drop_CA": {"drop": ["CA"]}, "drop_CA_WA": {"drop": ["CA", "WA"]}}
coef_rows, sum_rows = [], []
for spec, opt in SPECS.items():
    d = es.prepare(df, opt.get("drop", ()))
    kw = dict(region_year=opt.get("region_year", False), weighted=opt.get("weighted", False))
    m, ks, _ = es.fit(d, Y, **kw)
    mp, _, _ = es.fit(d, Y, pooled=True, **kw)
    pre = [es.ev_name(k) for k in ks if k < 0]
    p_pre = float(m.wald_test(", ".join(f"{n} = 0" for n in pre), scalar=True).pvalue)
    a1, s1 = es.combo(m, es.norm_weights(ks, (0, 4)))
    a2, s2 = es.combo(m, es.norm_weights(ks, (5, 10)))
    sum_rows.append({"spec": spec, "pretrend_p": round(p_pre, 3),
                     "pooled_pct": round(float(mp.params["post_win"]) * 100, 1), "pooled_se": round(float(mp.bse["post_win"]) * 100, 1),
                     "avg_k0_4_pct": round(a1 * 100, 1), "se_k0_4": round(s1 * 100, 1),
                     "avg_k5_10_pct": round(a2 * 100, 1), "se_k5_10": round(s2 * 100, 1), "n_obs": int(m.nobs)})
    for k in range(es.KMIN, es.KMAX + 1):
        b, se = (0.0, 0.0) if k == -1 else (float(m.params[es.ev_name(k)]), float(m.bse[es.ev_name(k)]))
        bn, sn = es.combo(m, es.norm_weights(ks, (k, k)))
        coef_rows.append({"spec": spec, "k": k, "coef": b, "se": se, "coef_norm": bn, "se_norm": sn,
                          "ci_low": bn - 1.96 * sn, "ci_high": bn + 1.96 * sn})
coefs, summ = pd.DataFrame(coef_rows), pd.DataFrame(sum_rows)
coefs.to_csv(OUT / "prison_event_study_coefficients.csv", index=False); summ.to_csv(OUT / "prison_summary.csv", index=False)

fig, ax = plt.subplots(figsize=(7, 4), dpi=150)
for spec, color, off, ls in (("baseline", "#0B3C5D", -0.15, "-"), ("weighted", "#2E8B57", 0, "--"), ("region_year", "#C8553D", 0.15, "-")):
    c = coefs[coefs.spec == spec].sort_values("k")
    ax.errorbar(c.k + off, c.coef_norm * 100, yerr=[(c.coef_norm - c.ci_low) * 100, (c.ci_high - c.coef_norm) * 100],
                fmt="o", ls=ls, ms=3, lw=1.1, capsize=1.5, color=color, label=spec.replace("_", " "))
ax.set_xticks(range(es.KMIN, es.KMAX + 1, 2)); ax.axhline(0, color="#6B7280", lw=.8); ax.axvline(-0.5, color="#6B7280", ls="--", lw=.8)
ax.set_xlabel("Years since law took effect"); ax.set_ylabel("% difference in prison rate vs. comparison states\n(relative to average of pre-law years)", fontsize=8)
ax.set_title("Prison rate: treated vs. comparison states", loc="left", fontsize=11); ax.legend(frameon=False, fontsize=8)
for s in ("top", "right"): ax.spines[s].set_visible(False)
fig.tight_layout(); fig.savefig(OUT / "prison_event_study.png"); plt.close(fig)

g = df[df.year.between(1979, 2005)].groupby(["year", "treated_ever"])[Y].mean().unstack()
fig, ax = plt.subplots(figsize=(7, 3.8), dpi=150); ax.axvspan(1993, 1995, color="#E5E7EB")
ax.plot(g.index, g[1], color="#0B3C5D", lw=1.8, label="24 three-strikes states"); ax.plot(g.index, g[0], color="#C8553D", lw=1.8, label="26 never-adopting states")
ax.set_xlabel("Year"); ax.set_ylabel("State prison rate (Vera)"); ax.legend(frameon=False)
ax.set_title("Prison rates, treated vs. comparison states (state means)", loc="left", fontsize=10)
for s in ("top", "right"): ax.spines[s].set_visible(False)
fig.tight_layout(); fig.savefig(OUT / "prison_group_means.png"); plt.close(fig)
print("\n=== Prison-rate event study (percent differences vs. comparison states; relative to pre-law average) ===")
print(summ.to_string(index=False)); print(f"\nSaved to {OUT}/")
