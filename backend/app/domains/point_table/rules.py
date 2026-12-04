from __future__ import annotations

from fractions import Fraction as F
from typing import Sequence

PM_TARGET = 20
SHORT_STAFF_DIVISOR = 20

CLOSING   = ([(F(97, 100), 60), (F(95, 100), 50), (F(94, 100), 40)], 35)
FIRST_VIS = ([(F(99, 100), 30), (F(90, 100), 25), (F(84, 100), 15)], 10)
THD       = ([(F(25, 100), 20), (F(20, 100), 15), (F(15, 100), 10)], 5)
PM_DONE   = ([(F(99, 100), 50), (F(94, 100), 45), (F(90, 100), 40)], 30)
EFF_PM    = ([(F(99, 100), 40), (F(90, 100), 35), (F(84, 100), 30)], 20)
BEYOND    = ([(F(29, 100), 50), (F(20, 100), 40), (F(10, 100), 25)], 10)

INSTALL_OPEN = ({0: 20, 1: 15, 2: 10}, 0)
REPEATED     = ({0: 30, 1: 25, 2: 15}, 0)

W_FIRST, W_PM, W_DEALER, W_OTHER = F(1, 2), F(2, 5), F(1, 5), F(1, 10)
DEFAULT_DEALER, DEFAULT_RAPL, DEFAULT_EFF_PM = 50, 0, 100


def band(value: F, table: tuple[Sequence[tuple[F, int]], int]) -> int:
    bands, default = table
    for threshold, pts in bands:
        if value > threshold:
            return pts
    return default


def count_points(n: int, table: tuple[dict[int, int], int]) -> int:
    mapping, default = table
    return mapping.get(n, default)


def ratio(num: int, den: int) -> F:
    return F(num, den) if den else F(0)


def to_fraction(x) -> F:
    return F(str(x))


def score(m: dict) -> dict:
    closing = ratio(m["undernorm"], m["calls"])
    first = ratio(m["first_visit"], m["calls"])
    thd = ratio(m["thd_online"], m["thd_total"])
    pm = F(m["pm_done"], PM_TARGET)
    eff = to_fraction(m["eff_pm_pct"]) / 100
    beyond = F(m["short_staff"], SHORT_STAFF_DIVISOR)

    p_close, p_first, p_thd = band(closing, CLOSING), band(first, FIRST_VIS), band(thd, THD)
    p_inst = count_points(m["install_open"], INSTALL_OPEN) if m["install_open"] is not None else 0
    p_pm, p_eff = band(pm, PM_DONE), band(eff, EFF_PM)
    p_rep = count_points(m["repeated"], REPEATED)
    p_beyond = band(beyond, BEYOND)
    dealer, rapl = to_fraction(m["dealer_rating"]), to_fraction(m["rapl"])

    g = (p_close + p_inst + p_first + p_thd) * W_FIRST
    k = (p_pm + p_eff + p_rep) * W_PM
    mm = dealer * W_DEALER
    p = (rapl + p_beyond) * W_OTHER
    total = g + k + p
    f = float
    return {
        "closing_pct": f(closing) * 100, "closing_pts": p_close,
        "install_pts": p_inst,
        "first_visit_pct": f(first) * 100, "first_visit_pts": p_first,
        "thd_pct": f(thd) * 100, "thd_pts": p_thd, "w1": f(g),
        "pm_pct": f(pm) * 100, "pm_pts": p_pm,
        "eff_pm_pts": p_eff, "repeated_pts": p_rep, "w2": f(k),
        "dealer_pts": f(dealer), "w3": f(mm),
        "rapl_pts": f(rapl), "beyond_pct": f(beyond) * 100, "beyond_pts": p_beyond, "w4": f(p),
        "total": round(f(total), 2),
    }