"""The tests a cause must pass. Fixed code: agents can run these but not change them.

Each returns a dict with "passed", plus the numbers behind it.
"""
UNUSUAL_PCT = 8     # a week has to move more than this to be worth explaining
MOST = 0.60         # a cause must account for at least this share of the change


def _one(db, sql, **p):
    return db.execute(sql, p).fetchone()


def _week(db, week, where="1=1"):
    return _one(db, f"SELECT SUM(visits), SUM(signups) FROM daily WHERE week_start=:w AND {where}", w=week)


def _segment(segment):
    kind, _, value = (segment or "").partition(":")
    allowed = {"channel": {"paid_search", "organic", "email", "partners"},
               "device": {"web", "mobile"}, "rate": {"conversion"}}
    if value not in allowed.get(kind, ()):
        raise ValueError(f"Unknown segment {segment!r}. Use one named in the runbook.")
    return kind, value


def is_it_unusual(db, week, prev, **_):
    now, before = _week(db, week)[1], _week(db, prev)[1]
    pct = 100 * (now - before) / before
    return {"passed": abs(pct) > UNUSUAL_PCT, "signups_now": now, "signups_before": before,
            "change": now - before, "change_pct": round(pct, 1), "normal_range_pct": UNUSUAL_PCT}


def fair_comparison(db, week, prev, **_):
    issues = []
    for w in (prev, week):
        for day, note in db.execute("SELECT day,note FROM data_quality WHERE week_start=? AND status!='ok'", (w,)):
            issues.append({"reason": "tracking_outage", "day": day, "note": note})
        for day, name in db.execute("SELECT day,name FROM holidays WHERE week_start=?", (w,)):
            issues.append({"reason": "holiday", "day": day, "note": name})
        for day, name in db.execute("SELECT start,name FROM promotions WHERE week_start=?", (w,)):
            issues.append({"reason": "promotion_ended" if w == prev else "promotion_running", "day": day, "note": name})
    return {"passed": not issues, "issues": issues}


def rival_explanations(db, week, prev, segment=None, **_):
    """How much of the change sits in the suspect, and does anything else rival it?"""
    kind, value = _segment(segment)
    (v1, s1), (v0, s0) = _week(db, week), _week(db, prev)
    total = s1 - s0
    if total == 0:
        return {"passed": False, "segment": segment, "note": "There is no change to explain."}
    if kind == "rate":
        share = v1 * (s1 / v1 - s0 / v0) / total
        falls = {}
        for d in ("web", "mobile"):
            (a, b), (c, e) = _week(db, week, f"device='{d}'"), _week(db, prev, f"device='{d}'")
            falls[d] = round(100 * ((b / a) / (e / c) - 1), 1)
        overall = 100 * ((s1 / v1) / (s0 / v0) - 1)
        everywhere = all(f / overall > 0.5 for f in falls.values()) if overall else False
        return {"passed": share >= MOST and everywhere, "segment": segment,
                "share_of_change_pct": round(100 * share), "conversion_change_by_device_pct": falls}
    shares = {}
    for (name,) in db.execute(f"SELECT DISTINCT {kind} FROM daily ORDER BY 1").fetchall():
        shares[name] = round(100 * (_week(db, week, f"{kind}='{name}'")[1] - _week(db, prev, f"{kind}='{name}'")[1]) / total)
    mine = shares.pop(value)
    return {"passed": mine >= 100 * MOST, "segment": segment, "share_of_change_pct": mine,
            "left_over_pct": 100 - mine, "other_shares_pct": shares}


def persistence(db, week, prev, segment=None, from_day=None, **_):
    """Normal before the suspect started, and down every day after it?"""
    kind, value = _segment(segment)
    if not from_day:
        raise ValueError("persistence needs from_day, the date the suspect started (YYYY-MM-DD).")
    where = "1=1" if kind == "rate" else f"{kind}='{value}'"
    measure = "SUM(visits)*1.0" if kind == "channel" else "SUM(signups)*1.0/SUM(visits)"
    rows = db.execute(f"SELECT day,{measure} FROM daily WHERE week_start IN (?,?) AND {where} GROUP BY day", (week, prev)).fetchall()
    by = dict(rows)
    days = sorted(d for d in by if d >= week)
    shift = lambda d: _one(db, "SELECT date(:d,'-7 day')", d=d)[0]
    pct = {d: round(100 * (by[d] / by[shift(d)] - 1), 1) for d in days}
    before, after = [p for d, p in pct.items() if d < from_day], [p for d, p in pct.items() if d >= from_day]
    return {"passed": bool(after) and all(p > -12 for p in before) and all(p < -12 for p in after),
            "segment": segment, "from_day": from_day, "daily_change_pct": pct,
            "measured": "visits" if kind == "channel" else "conversion"}


def value_for_money(db, week, prev, segment=None, **_):
    """What the company saved for each sign-up it lost, against the most it is happy to pay for one."""
    kind, value = _segment(segment)
    spend = dict(db.execute("SELECT week_start,spend FROM spend WHERE channel=?", (value,)).fetchall()) if kind == "channel" else {}
    if week not in spend or prev not in spend:
        raise ValueError("There is no spend in the tables for this segment. Use request_data to ask whoever owns it.")
    target = _one(db, "SELECT max_cost_per_signup FROM targets WHERE channel=:c", c=value)
    if not target:
        raise ValueError("There is no target cost for this segment.")
    lost = _week(db, prev, f"channel='{value}'")[1] - _week(db, week, f"channel='{value}'")[1]
    saved = spend[prev] - spend[week]
    if lost <= 0 or saved <= 0:
        raise ValueError("Spend and sign-ups didn't both fall, so there is no trade-off to measure.")
    cost = round(saved / lost, 2)
    return {"passed": cost <= target[0], "segment": segment, "spend_before": spend[prev], "spend_now": spend[week], "spend_saved": saved,
            "signups_lost": lost, "saved_per_signup_lost": cost, "most_we_pay_per_signup": target[0],
            "meaning": "passed means the lost sign-ups were worth more than the money saved"}


TESTS = {f.__name__: f for f in (is_it_unusual, fair_comparison, rival_explanations, persistence, value_for_money)}
