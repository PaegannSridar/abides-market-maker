import numpy as np
from abides_core import abides
from abides_markets.configs import rmsc04
from abides_markets.utils import generate_latency_model
from avellaneda_stoikov_mm import ASMarketMaker
import pandas as pd
import os
from multiprocessing import Pool

"""
- Builds all 2,400 combinations from your lists, then randomly picks 50, with a fixed seed so the selection is reproducible.
- Runs each combination on 5 search seeds, in parallel.
- Summarises each combination: mean, std, mean / SE, mean / std, % profitable days, spread capture, inventory P&L and average fills.
- Prints three rankings: top 3 by mean profit, top 3 lowest std (profitable only), and top 3 by mean / std.
- Validates all the winners 5 new seeds they were never chosen on.
"""
rng = np.random.default_rng(seed=17)
gammas = rng.uniform(low=0.001, high=0.05, size=30)
horizons = rng.uniform(low=5, high=100, size=30)
ks = [2, 1, 0.5, 0.4]

def build_combos():
    all_combos = [(float(g), float(h), float(k)) for g in gammas for h in horizons for k in ks]
    picker = np.random.default_rng(seed=99)
    chosen = picker.choice(len(all_combos), size=50, replace=False)
    return [all_combos[i] for i in chosen]

def run_one(job):
    combo_id, gamma, horizon, k, seed = job
    row = {"combo": combo_id, "gamma": gamma, "horizon_s": horizon, "k": k, "seed": seed}
    try:
        config = rmsc04.build_config(seed=seed, end_time="18:00:00", num_noise_agents=600,
                                     num_value_agents=300, num_momentum_agents=15)
        config["stdout_log_level"] = "WARNING"

        agents = config["agents"]
        my_id = len(agents)
        agents.append(
            ASMarketMaker(
                id=my_id,
                starting_cash=10_000_000,
                symbols=["ABM"],
                gamma=gamma,
                k=k,
                horizon_s=horizon,
                name="ASMarketMaker",
                agent_type="ASMarketMaker",
                random_state=np.random.RandomState(seed=seed + 1),
            )
        )
        config["agent_latency_model"] = generate_latency_model(len(agents))

        end_state = abides.run(config)
        me = end_state["agents"][my_id]

        mid = (me.known_bids["ABM"][0][0] + me.known_asks["ABM"][0][0]) / 2
        profit = me.holdings["CASH"] + mid * me.get_holdings("ABM") - 10_000_000
        spread_capture = sum((m - p) * q for _, q, p, m in me.fills)

        row.update({
            "profit": profit / 100,
            "spread_capture": spread_capture / 100,
            "inventory_pnl": (profit - spread_capture) / 100,
            "fills": len(me.fills),
            "error": None,
        })
    except Exception as e:
        row.update({"profit": np.nan, "error": repr(e)})
    return row


def run_jobs(jobs, label):
    rows = []
    with Pool(3) as pool:
        for i, row in enumerate(pool.imap_unordered(run_one, jobs), 1):
            rows.append(row)
            status = row["error"] or f"${row['profit']:,.2f}"
            print(f"[{i}/{len(jobs)}] combo {row['combo']} seed {row['seed']}: {status}")
    df = pd.DataFrame(rows)
    failed = df[df["error"].notna()]
    if len(failed):
        print("\nFAILED RUNS:")
        print(failed[["combo", "seed", "error"]].to_string(index=False))
    return df[df["error"].isna()]

def summarise(df):
    out = []
    for (combo, gamma, horizon, k), g in df.groupby(["combo", "gamma", "horizon_s", "k"]):
        p = g["profit"].to_numpy()
        n = len(p)
        std = p.std(ddof=1) if n > 1 else np.nan
        out.append({
            "combo": combo, "gamma": gamma, "horizon_s": horizon, "k": k, "runs": n,
            "mean": p.mean(),
            "std": std,
            "mean/se": p.mean() / (std / np.sqrt(n)) if n > 1 and std > 0 else np.nan,
            "mean/std": p.mean() / std if n > 1 and std > 0 else np.nan,
            "pct_profitable": 100 * np.mean(p > 0),
            "spread_capture": g["spread_capture"].mean(),
            "inventory_pnl": g["inventory_pnl"].mean(),
            "avg_fills": g["fills"].mean(),
        })
    return pd.DataFrame(out)

if __name__ == "__main__":
    combos = build_combos()
    jobs = [(i, g, h, k, s) for i, (g, h, k) in enumerate(combos) for s in range(1, 6)]
    table = summarise(run_jobs(jobs, "SEARCH"))

    columns = ["gamma", "horizon_s", "k", "mean", "std", "mean/std", "pct_profitable"]

    print("\nTop 3 by mean profit:")
    print(table.sort_values("mean", ascending=False).head(3)[columns])

    print("\nTop 3 lowest std (profitable only):")
    print(table[table["mean"] > 0].sort_values("std").head(3)[columns])

    best = table.sort_values("mean/std", ascending=False).iloc[0]
    print(f"\nBest by mean/std: gamma={best.gamma:.4f}, horizon={best.horizon_s:.1f}, k={best.k}")

    val_jobs = [(int(best.combo), best.gamma, best.horizon_s, best.k, s) for s in range(6, 11)]
    print("\nBest combination on new seeds:")
    print(summarise(run_jobs(val_jobs, "VALIDATION"))[columns])