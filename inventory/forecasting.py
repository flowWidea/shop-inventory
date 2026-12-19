"""Demand forecast (linear regression on weekly sales) and reorder maths."""
from datetime import timedelta
from math import ceil, sqrt
from statistics import mean, stdev

from django.utils import timezone

Z = {"90": 1.28, "95": 1.65, "99": 2.33}
MIN_DAYS = 14


def daily_demand(product):
    """Units sold per day, up to 84 complete days, oldest first."""
    today = timezone.localdate()
    totals = {}
    for sold_at, qty in product.sales.filter(cancelled=False).values_list("sold_at", "quantity"):
        day = timezone.localtime(sold_at).date()
        totals[day] = totals.get(day, 0) + float(qty)
    if not totals:
        return []
    days = min(84, (today - min(totals)).days)
    return [totals.get(today - timedelta(days=n), 0) for n in range(days, 0, -1)]


def weekly(daily):
    start = len(daily) % 7
    return [sum(daily[i:i + 7]) for i in range(start, len(daily), 7)]


def forecast(weeks, ahead=4):
    """Return (value, low, high) per future week, with an approximate 95% range."""
    n = len(weeks)
    xs, x_mean, y_mean = range(n), (n - 1) / 2, mean(weeks)
    slope = 0
    if n >= 4:
        slope = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, weeks)) / sum(
            (x - x_mean) ** 2 for x in xs
        )
    errors = [y - (y_mean + slope * (x - x_mean)) for x, y in zip(xs, weeks)]
    spread = 1.96 * sqrt(sum(e * e for e in errors) / max(n - 2, 1))
    result = []
    for x in range(n, n + ahead):
        value = y_mean + slope * (x - x_mean)
        result.append(tuple(round(max(v, 0), 1) for v in (value, value - spread, value + spread)))
    return result


def backtest(weeks):
    """Hide the last 4 weeks, forecast them, and return the mean absolute error."""
    if len(weeks) < 8:
        return None
    predicted = forecast(weeks[:-4])
    return round(mean(abs(p[0] - actual) for p, actual in zip(predicted, weeks[-4:])), 1)


def reorder_plan(daily, lead_days, stock, on_order=0, service="95"):
    """Safety stock = z * daily std dev * sqrt(lead time)."""
    if len(daily) < MIN_DAYS or not sum(daily):
        return None
    average = mean(daily)
    safety = Z[service] * stdev(daily) * sqrt(lead_days)
    point = average * lead_days + safety
    order = 0
    if stock + on_order <= point:
        order = ceil(point + average * 14 - stock - on_order)
    return {
        "average": round(average, 1),
        "safety": ceil(safety),
        "point": ceil(point),
        "days_left": int(stock / average),
        "shortfall": max(average * lead_days - stock, 0),
        "order": order,
        "at_risk": stock <= point,
    }
    
    



def demand_ahead(daily, days):
    """Expected units over the next `days` days, or None if history is too short."""
    if len(daily) < MIN_DAYS:
        return None
    weeks = weekly(daily)
    if len(weeks) < 4:
        return round(mean(daily) * days, 1)
    future = forecast(weeks, ahead=ceil(days / 7))
    full, rest = divmod(days, 7)
    total = sum(f[0] for f in future[:full]) + (future[full][0] * rest / 7 if rest else 0)
    return round(total, 1)


def backtest_rows(weeks):
    """(predicted, actual) for the last 4 weeks, forecast from earlier weeks only."""
    if len(weeks) < 8:
        return []
    predicted = forecast(weeks[:-4])
    return [(p[0], a) for p, a in zip(predicted, weeks[-4:])]


def accuracy(rows):
    """100 minus the total error as a share of actual sales, never below 0."""
    actual = sum(a for _, a in rows)
    if not actual:
        return None
    return max(0, round(100 - sum(abs(p - a) for p, a in rows) / actual * 100))