# Market-Making Agent in ABIDES

A market-making trading agent tested in [ABIDES](https://github.com/jpmorganchase/abides-jpmc-public),
J.P. Morgan's agent-based market simulator. The agent trades alongside ~1,100 simulated
traders (noise, value, momentum and market-maker agents) in the RMSC04 market configuration.

## Strategy

- **Market data:** L3 order book subscription (every 0.5 s), converted to total size per price level.
- **Fair price:** imbalance-weighted depth price over the top 3 levels. Each side's
  volume-weighted average price is weighted by the *opposite* side's volume, so heavy
  buying interest moves the fair price towards the ask.
- **Quotes:** a bid just below and an ask just above the fair price.
- **Inventory control:** order sizes lean against the current position (bigger asks
  when long, bigger bids when short).
- **Queue priority:** quotes still at a good price are kept rather than cancelled and
  re-sent, to keep their place in the queue.

## Results

*In progress: multi-seed evaluation against the built-in market maker.*

## Setup

Tested on macOS (Apple Silicon) with Python 3.10.

1. Clone ABIDES from its GitHub repository into its own folder, next to this one:
   `git clone https://github.com/jpmorganchase/abides-jpmc-public.git`
2. Inside the ABIDES folder, create and activate a Python 3.10 virtual environment, then:
   - Install the dependencies with the pinned versions in `requirements.txt` from this repository.
   - Install the packages: `abides-core`, `abides-markets` (editable: `pip install -e abides-markets`) and `abides-gym`.
3. **Patch needed:** ABIDES depends on `pomegranate==0.14.x`, which doesn't install on
   Python 3.10. I replaced its single use in
   `abides_markets/models/order_size_model.py` with an equivalent numpy sampler
   (same mixture distribution).
4. Run the simulation from this folder, using the ABIDES virtual environment:
   `python run_simulation.py`

## Limitations

- The other agents follow fixed rules and don't adapt to this agent, so results in
  simulation don't imply profitability in real markets.
- Each run simulates a single trading day; robustness is assessed over many random seeds.

## Files

- `my_market_maker.py`: the agent
- `run_simulation.py`: adds the agent to the RMSC04 market and runs one simulated day
- `requirements.txt`: dependency versions that work with ABIDES on Python 3.10