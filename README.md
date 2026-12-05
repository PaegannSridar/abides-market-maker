# Market-Making Agent in ABIDES

A market-making trading agent tested in [ABIDES](https://github.com/jpmorganchase/abides-jpmc-public),
J.P. Morgan's agent-based market simulator. The agent trades alongside ~1,100 simulated
traders (noise, value, momentum and market-maker agents) in the RMSC04 market configuration.

## Strategy

- **Market data:** L3 order book subscription (every 0.1 s), converted to total size per price level.
- **Own orders removed:** the agent subtracts its own resting orders from the book before
  pricing, so its quotes don't influence its own fair value.
- **Fair price:** imbalance-weighted depth price over the top 3 levels. Each side's
  volume-weighted average price is weighted by the *opposite* side's volume, so heavy
  buying interest moves the fair price towards the ask.
- **Quotes:** a bid 1 cent below and an ask 1 cent above the fair price.
- **Inventory control:** order sizes lean against the current position (bigger asks
  when long, bigger bids when short).
- **Queue priority:** quotes at the target price, or 1 cent behind it, are kept rather
  than cancelled and re-sent, preserving their place in the queue (the one behind acts
  as a second "cushion" level).
- **Stale-quote picking:** sells into resting bids more than 10 cents above the fair price
  and buys resting asks more than 10 cents below it. Any unfilled remainder is cancelled
  straight away, giving immediate-or-cancel behaviour.

## Results

10 simulated days (seeds 20–30), market open 09:30–18:00, RMSC04 configuration.
Profit per day in dollars, starting capital $100,000.

| Metric | Version 1 | Version 2 |
|---|-----------|-----------|
| Seeds run | 10        | 10        |
| Mean profit | −$135.88  | −$24.68   |
| Median profit | −$140.83  | −$19.03   |
| Std deviation | $114.15   | $71.27    |
| Std error of mean | $36.10    | $22.54    |
| Mean / std error | −3.76     | −1.10     |
| Profitable days | 10%       | 40%       |
| Worst day | −$323.97  | −$158.84  |
| Best day | $68.25    | $95.38    |
| Mean / std | −1.19     | −0.35     |

- **Version 1:** quotes 1¢ either side of the fair price, cancels all orders each update, ±50 position limit.
- **Version 2:** adds own-order removal, queue keeping with a cushion level, position-based order sizes, and stale-quote picking.

**Interpretation:** neither version shows a statistically significant edge (|mean / std error| < 2).
The basic version is close to a significant loss, consistent with adverse selection when quoting
inside the spread.

**Interpretation:** neither version shows a statistically significant edge (|mean/SE| < 2).
The basic version is close to a significant loss, consistent with adverse selection when
quoting inside the spread.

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