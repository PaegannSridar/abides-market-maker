from typing import Optional, List, Tuple

import numpy as np
import math

from abides_markets.agents import TradingAgent
from abides_core import Message, NanosecondTime
from abides_core.utils import str_to_ns

from abides_markets.orders import Side, LimitOrder
from abides_markets.messages.marketdata import L3DataMsg, L3SubReqMsg


class MyAgent(TradingAgent):
    def __init__(self,
                 id : int,
                 starting_cash,
                 symbols : List[str],
                 spread : int = 1,
                 name : Optional[str] = None,
                 agent_type : Optional[str]=None,
                 random_state : Optional[np.random.RandomState]=None,
                 wake_up_freq : NanosecondTime = str_to_ns("60s"),
                 log_orders=True,) -> None:
        super().__init__(id, name, agent_type, random_state, starting_cash, log_orders)
        # How frequently to trade
        self.wake_up_freq = wake_up_freq
        self.symbols = symbols
        self.spread = spread
        self.subscribe = True
        self.subscription_requested = False
        self.detailed_bids = {}
        self.detailed_asks = {}
    def wakeup(self, current_time : NanosecondTime) -> None:
        can_trade = super().wakeup(current_time)
        if self.subscribe and not self.subscription_requested:
            super().request_data_subscription(
                L3SubReqMsg(
                    symbol=self.symbols[0],
                    freq=int(5e8)
                )
            )
            self.subscription_requested = True
    def receive_message(
        self, current_time: NanosecondTime, sender_id: int, message: Message
    ) -> None:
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
                self.place_orders()

    def place_orders(self) -> None:
        position = self.get_holdings(self.symbols[0])
        fair_price = self.calculate_fair_price(self.known_bids[self.symbols[0]], self.known_asks[self.symbols[0]])
        should_place_bid = True
        should_place_ask = True

        bid_price = math.floor(fair_price - self.spread)
        bid_size = int(math.floor(max(10 - 0.5 * position, 0)))
        ask_price = math.ceil(fair_price + self.spread)
        ask_size = int(math.floor(max(10 + 0.5 * position, 0)))
        order_ids = self.orders.keys()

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



    def calculate_fair_price(self, bids: List[Tuple[int, int]], asks: List[Tuple[int, int]]) -> float:
        n = min(len(bids), len(asks), 3)

        bid_volume = sum([bid[1] for bid in bids[:n]])
        ask_volume = sum([ask[1] for ask in asks[:n]])
        avg_bid = sum([math.prod(bid) for bid in bids[:n]])/bid_volume
        avg_ask = sum([math.prod(ask) for ask in asks[:n]])/ask_volume
        fair_price = (avg_bid * ask_volume + avg_ask * bid_volume)/(bid_volume + ask_volume)

        return fair_price

    def get_wake_frequency(self) -> NanosecondTime:
        return self.wake_up_freq