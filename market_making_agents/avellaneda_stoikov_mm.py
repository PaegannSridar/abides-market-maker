from typing import Optional, List, Tuple

import numpy as np
import math

from abides_markets.agents import TradingAgent
from abides_core import Message, NanosecondTime
from abides_core.utils import str_to_ns

from abides_markets.orders import Side, LimitOrder, Order
from abides_markets.messages.marketdata import L3DataMsg, L3SubReqMsg


class ASMarketMaker(TradingAgent):
    def __init__(self,
                 id: int,
                 starting_cash,
                 symbols: List[str],
                 gamma: float = 0.001,
                 k: float = 0.5,
                 horizon_s: float = 60.0,
                 order_size: int = 10,
                 max_position: int = 50,
                 min_half_spread: float = 0.5,
                 sigma_window: int = 600,
                 sigma_default: float = 1.0,
                 snapshot_freq: int = int(1e8),
                 name: Optional[str] = None,
                 agent_type: Optional[str] = None,
                 random_state: Optional[np.random.RandomState] = None,
                 wake_up_freq: NanosecondTime = str_to_ns("60s"),
                 log_orders=False, ) -> None:
        super().__init__(id, name, agent_type, random_state, starting_cash, log_orders)
        self.symbols = symbols
        self.gamma = gamma  # Risk aversion. Higher means stronger inventory skew and wider spreads.
        self.k = k  # Fill sensitivity. Higher means tighter quotes
        self.horizon_s = horizon_s  # How far ahead it worries about inventory risk. Longer means stronger skew.
        self.order_size = order_size    # Size per quote
        self.max_position = max_position    # Inventory limit
        self.min_half_spread = min_half_spread
        self.sigma_default = sigma_default
        self.sigma_window = sigma_window
        self.snapshot_freq = snapshot_freq
        self.dt_s = snapshot_freq / 1e9
        self.wake_up_freq = wake_up_freq
        self.subscription_requested = False
        self.fills = []
        self.now = 0
        self.mid_history = []

    def wakeup(self, current_time: NanosecondTime) -> None:
        super().wakeup(current_time)
        if not self.subscription_requested:
            super().request_data_subscription(
                L3SubReqMsg(symbol=self.symbols[0], freq=self.snapshot_freq)
            )
            self.subscription_requested = True

    def receive_message(self, current_time: NanosecondTime, sender_id: int, message: Message) -> None:
        self.now = current_time
        super().receive_message(current_time, sender_id, message)
        if self.mkt_open is None or current_time < self.mkt_open or self.mkt_closed:
            return

        if isinstance(message, L3DataMsg):
            if not message.bids or not message.asks:
                return
            symbol = message.symbol
            self.known_bids[symbol] = [(p, sum(s)) for p, s in message.bids]
            self.known_asks[symbol] = [(p, sum(s)) for p, s in message.asks]

            full_mid = (self.known_bids[symbol][0][0] + self.known_asks[symbol][0][0]) / 2
            self.mid_history.append((self.now, full_mid))
            self.place_orders()

    def remove_own_orders(self, levels: List[Tuple[int, int]], side: Side) -> List[Tuple[int, int]]:
        sizes = dict(levels)
        for order in list(self.orders.values()):
            if isinstance(order, LimitOrder) and order.side == side and order.limit_price in sizes:
                sizes[order.limit_price] -= order.quantity
        return [(p, s) for p, s in sizes.items() if s > 0]

    def estimate_sigma(self) -> float:
        recent_mids = [mid for _, mid in self.mid_history[-(self.sigma_window + 1):]]
        if len(recent_mids) < 31:
            return self.sigma_default
        changes = np.diff(recent_mids)
        per_snapshot = float(np.std(changes, ddof=1))
        return per_snapshot / math.sqrt(self.dt_s)

    def place_orders(self) -> None:
        symbol = self.symbols[0]
        position = self.get_holdings(symbol)

        bids = self.remove_own_orders(self.known_bids[symbol], Side.BID)
        asks = self.remove_own_orders(self.known_asks[symbol], Side.ASK)
        if not bids or not asks:
            self.cancel_all_orders()
            return

        mid = (bids[0][0] + asks[0][0]) / 2
        best_bid = self.known_bids[symbol][0][0]
        best_ask = self.known_asks[symbol][0][0]

        sigma = self.estimate_sigma()
        risk = self.gamma * sigma ** 2 * self.horizon_s

        reservation = mid - position * risk
        total_spread = risk + (2 / self.gamma) * math.log(1 + self.gamma / self.k)
        half_spread = max(total_spread / 2, self.min_half_spread)

        bid_price = min(math.floor(reservation - half_spread), best_ask - 1)
        ask_price = max(math.ceil(reservation + half_spread), best_bid + 1)

        want_bid = (position + self.order_size <= self.max_position
                    and self.holdings["CASH"] > bid_price * self.order_size)
        want_ask = position - self.order_size >= -self.max_position

        have_bid = False
        have_ask = False
        for order in list(self.orders.values()):
            if not isinstance(order, LimitOrder):
                continue
            if order.side == Side.BID:
                if want_bid and not have_bid and order.limit_price == bid_price:
                    have_bid = True
                else:
                    self.cancel_order(order)
            else:
                if want_ask and not have_ask and order.limit_price == ask_price:
                    have_ask = True
                else:
                    self.cancel_order(order)

        if want_bid and not have_bid:
            self.place_limit_order(symbol, self.order_size, Side.BID, bid_price)
        if want_ask and not have_ask:
            self.place_limit_order(symbol, self.order_size, Side.ASK, ask_price)

    def get_wake_frequency(self) -> NanosecondTime:
        return self.wake_up_freq

    def order_executed(self, order: Order) -> None:
        super().order_executed(order)
        mid = self.mid_history[-1][1] if self.mid_history else order.fill_price
        signed_qty = order.quantity if order.side == Side.BID else -order.quantity
        self.fills.append((self.now, signed_qty, order.fill_price, mid))