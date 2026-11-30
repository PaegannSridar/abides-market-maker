import time
import numpy as np
from abides_core import abides
from abides_markets.configs import rmsc04
from abides_markets.utils import generate_latency_model
from my_market_maker import MyAgent

SEED = 20

start = time.time()
config = rmsc04.build_config(seed=SEED, end_time="18:00:00")

# Add my agent at the end of the agent list
agents = config["agents"]
my_id = len(agents)
agents.append(
    MyAgent(
        id=my_id,
        starting_cash=10_000_000,
        symbols=["ABM"],
        spread=1,
        name="MyAgent",
        agent_type="MyAgent",
        random_state=np.random.RandomState(seed=SEED + 1),
        log_orders=False,
    )
)

# Latency table must match the new number of agents
config["agent_latency_model"] = generate_latency_model(len(agents))

end_state = abides.run(config)
print(f"\nSimulation finished in {time.time() - start:.1f} s")

agents = end_state["agents"]
print(f"Number of agents: {len(agents)}")

exchange = agents[0]
book = exchange.order_books["ABM"]
print("Last trade price (cents):", getattr(book, "last_trade", "n/a"))

me = agents[my_id]
print("My final holdings:", me.holdings)