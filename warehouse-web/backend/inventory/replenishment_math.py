"""Calculate the FR-09 store shortfall without reading or changing stock."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class StoreShortfall:
    lead_time_demand: Decimal
    safety_stock: Decimal
    available: Decimal
    confirmed_incoming: Decimal
    inventory_position: Decimal
    reorder_point: Decimal
    shortfall: Decimal


def calculate_store_shortfall(*, daily_forecast, lead_time_days, safety_stock, available, confirmed_incoming):
    """Use the consecutive daily forecast at the start of the requested planning window."""
    if type(lead_time_days) is not int or lead_time_days < 1:
        raise ValueError('Thời gian giao phải là số ngày nguyên dương.')
    if daily_forecast is None or lead_time_days > len(daily_forecast):
        raise ValueError('Dự báo chưa đủ ngày cho thời gian giao.')
    demand = daily_forecast[:lead_time_days]
    for quantity in (*demand, safety_stock, available, confirmed_incoming):
        if not isinstance(quantity, Decimal) or not quantity.is_finite() or quantity < 0:
            raise ValueError('Căn cứ dự báo và tồn kho phải là lượng Decimal hữu hạn, không âm.')
    lead_time_demand = sum(demand, Decimal(0))
    inventory_position = available + confirmed_incoming
    reorder_point = lead_time_demand + safety_stock
    return StoreShortfall(lead_time_demand, safety_stock, available, confirmed_incoming,
                          inventory_position, reorder_point, max(Decimal(0), reorder_point - inventory_position))
