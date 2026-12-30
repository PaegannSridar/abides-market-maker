from typing import Optional, List, Tuple

import numpy as np
import math

from abides_markets.agents import TradingAgent
from abides_core import Message, NanosecondTime
from abides_core.utils import str_to_ns

from abides_markets.orders import Side, LimitOrder, Order
from abides_markets.messages.marketdata import L3DataMsg, L3SubReqMsg


class MyAgent(TradingAgent):
    def __init__(self,
                 id: int,
                 starting_cash,
                 symbols: List[str],
                 spread: float = 1,
                 name: Optional[str] = None,
                 agent_type: Optional[str] = None,
                 random_state: Optional[np.random.RandomState] = None,
                 wake_up_freq: NanosecondTime = str_to_ns("60s"),
                 log_orders=True,
                 depth: int = 6,
                 fair_cap: Optional[float] = None, ) -> None:
        super().__init__(id, name, agent_type, random_state, starting_cash, log_orders)
        # How frequently to trade
        self.wake_up_freq = wake_up_freq
        self.symbols = symbols
        self.spread = spread
        self.depth = depth
        self.fair_cap = fair_cap
        self.subscribe = True
        self.subscription_requested = False
        self.detailed_bids = {}
        self.detailed_asks = {}
        self.fills = []
        self.now = 0
        self.mid_history = []

    def wakeup(self, current_time: NanosecondTime) -> None:
        can_trade = super().wakeup(current_time)
        if self.subscribe and not self.subscription_requested:
            super().request_data_subscription(
                L3SubReqMsg(
                    symbol=self.symbols[0],
                    freq=int(1e8)
                )
            )
            self.subscription_requested = True

    def receive_message(
            self, current_time: NanosecondTime, sender_id: int, message: Message
    ) -> None:
        self.now = current_time
        super().receive_message(current_time, sender_id, message)
        if self.mkt_open is None or current_time < self.mkt_open or self.mkt_closed:
            return

        if isinstance(message, L3DataMsg):
            if not message.bids or not message.asks:
                return
            else:
                self.detailed_asks[message.symbol] = message.asks
                self.detailed_bids[message.symbol] = message.bids
                self.known_bids[message.symbol] = [(i[0], sum(i[1])) for i in message.bids]
                self.known_asks[message.symbol] = [(i[0], sum(i[1])) for i in message.asks]
                self.mid_history.append((self.now, self.calculate_mid(self.known_bids["ABM"], self.known_asks["ABM"])))
                self.place_orders()

    def place_orders(self) -> None:
        position = self.get_holdings(self.symbols[0])

        known_bids_copy = dict(self.known_bids[self.symbols[0]])
        known_asks_copy = dict(self.known_asks[self.symbols[0]])
        order_ids = self.orders.keys()
        for order_id in order_ids:
            order = self.orders[order_id]
            if isinstance(order, LimitOrder):
                if order.side == Side.BID:
                    known_bids_copy[order.limit_price] = known_bids_copy[order.limit_price] - order.quantity
                else:
                    known_asks_copy[order.limit_price] = known_asks_copy[order.limit_price] - order.quantity
            else:
                continue

        cleaned_bids = [(price, size) for price, size in known_bids_copy.items() if size > 0]
        cleaned_asks = [(price, size) for price, size in known_asks_copy.items() if size > 0]

        fair_price = self.calculate_fair_price(cleaned_bids, cleaned_asks)
        if fair_price is None:
            self.cancel_all_orders()
            return None
        self.take_stale_quotes(fair_price)

        if self.fair_cap is not None:
            mid_price = self.mid_history[-1][1]
            if fair_price > mid_price:
                fair_price = min(fair_price, mid_price + self.fair_cap)
            else:
                fair_price = max(fair_price, mid_price - self.fair_cap)

        should_place_bid = True
        should_place_ask = True

        bid_price = math.floor(fair_price - self.spread)
        bid_size = int(math.floor(max(20 - 0.5 * position, 0)))
        ask_price = math.ceil(fair_price + self.spread)
        ask_size = int(math.floor(max(20 + 0.5 * position, 0)))

        for order_id in order_ids:
            order = self.orders[order_id]
            if isinstance(order, LimitOrder):
                if order.side == Side.BID:
                    if order.limit_price > bid_price or bid_price - order.limit_price > 1:
                        self.cancel_order(order)
                    elif order.limit_price == bid_price:
                        should_place_bid = False
                    else:
                        continue
                elif order.side == Side.ASK:
                    if order.limit_price < ask_price or order.limit_price - ask_price > 1:
                        self.cancel_order(order)
                    elif order.limit_price == ask_price:
                        should_place_ask = False
                    else:
                        continue

        if self.holdings["CASH"] > bid_price * bid_size and bid_size != 0 and should_place_bid:
            self.place_limit_order(self.symbols[0], bid_size, Side.BID, bid_price)

        if ask_size != 0 and should_place_ask:
            self.place_limit_order(self.symbols[0], ask_size, Side.ASK, ask_price)

    def calculate_fair_price(self, bids: List[Tuple[int, int]], asks: List[Tuple[int, int]]) -> Optional[float]:
        n = min(len(bids), len(asks), self.depth)

        bid_volume = sum([bid[1] for bid in bids[:n]])
        ask_volume = sum([ask[1] for ask in asks[:n]])
        if bid_volume == 0 or ask_volume == 0:
            return None
        else:
            avg_bid = sum([math.prod(bid) for bid in bids[:n]]) / bid_volume
            avg_ask = sum([math.prod(ask) for ask in asks[:n]]) / ask_volume
            fair_price = (avg_bid * ask_volume + avg_ask * bid_volume) / (bid_volume + ask_volume)

            return fair_price

    def take_stale_quotes(self, fair_price: float) -> None:
        for (price, size) in self.known_bids[self.symbols[0]]:
            if price - 10 > fair_price:
                self.place_limit_order(self.symbols[0], min(size, 10), Side.ASK, price)
            else:
                continue
        for (price, size) in self.known_asks[self.symbols[0]]:
            if price + 10 < fair_price:
                self.place_limit_order(self.symbols[0], min(size, 10), Side.BID, price)
            else:
                continue

    def get_wake_frequency(self) -> NanosecondTime:
        return self.wake_up_freq

    def order_executed(self, order: Order) -> None:
        super().order_executed(order)
        if order.side == Side.BID:
            self.fills.append((self.now, order.quantity, order.fill_price, self.mid_history[-1][1]))
        else:
            self.fills.append((self.now, -order.quantity, order.fill_price, self.mid_history[-1][1]))

    def calculate_mid(self, bids: List[Tuple[int, int]], asks: List[Tuple[int, int]]) -> Optional[float]:
        return (bids[0][0] + asks[0][0]) / 2