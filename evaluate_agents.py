import time
import numpy as np
from abides_core import abides
from abides_markets.configs import rmsc04
from abides_markets.utils import generate_latency_model
from my_market_maker3 import MyAgent


def run_simulation(seed):
    config = rmsc04.build_config(seed=seed, end_time="18:00:00", num_noise_agents=600, num_value_agents=300,
                                 num_momentum_agents=12)

    # Add my agent at the end of the agent list
    agents = config["agents"]
    my_id = len(agents)
    agents.append(
        MyAgent(
            id=my_id,
            starting_cash=10_000_000,
            symbols=["ABM"],
            name="MyAgent",
            agent_type="MyAgent",
            random_state=np.random.RandomState(seed=seed + 1),
            log_orders=False,
        )
    )

    # Latency table must match the new number of agents
    config["agent_latency_model"] = generate_latency_model(len(agents))

    end_state = abides.run(config)

    my_agent = agents[my_id]

    total = 0
    for i in my_agent.fills:
        total = total + (i[3] - i[2]) * i[1]

    profit = calculate_profit(my_agent)
    spread_capture = total/100
    inventory_pl =  profit - spread_capture
    return (profit, spread_capture, inventory_pl)


def calculate_profit(agent):
    mid_price = (agent.known_bids["ABM"][0][0] + agent.known_asks["ABM"][0][0]) / 2
    profit = agent.holdings["CASH"] + mid_price * agent.get_holdings("ABM") - agent.starting_cash
    return profit / 100


if __name__ == "__main__":
    profits = []
    for i in range(10, 13):
        (profit, spread_capture, inventory_pl) = run_simulation(i)
        profits.append(profit)
        print(f"Run {i} spread capture: ${round(spread_capture, 2)}")
        print(f"Run {i} inventory P&L: ${round(inventory_pl, 2)}")
        print(f"Run {i} profit: ${round(profit, 2)}")

    profits = np.array(profits)
    n = len(profits)

    mean = np.mean(profits)
    median = np.median(profits)
    std = np.std(profits, ddof=1)
    std_error = std / np.sqrt(n)
    pct_profitable = 100 * np.sum(profits > 0) / n
    worst = np.min(profits)
    best = np.max(profits)
    consistency = mean / std if std > 0 else float("nan")

    print("\n=== SUMMARY ===")
    print(f"Seeds run:            {n}")
    print(f"Mean profit:          ${mean:,.2f}")
    print(f"Median profit:        ${median:,.2f}")
    print(f"Std deviation:        ${std:,.2f}")
    print(f"Std error of mean:    ${std_error:,.2f}")
    print(f"Mean / std error:     {mean / std_error:.2f}")
    print(f"Profitable days:      {pct_profitable:.0f}%")
    print(f"Worst day:            ${worst:,.2f}")
    print(f"Best day:             ${best:,.2f}")
    print(f"Mean / std:           {consistency:.2f}")
