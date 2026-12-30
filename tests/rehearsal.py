"""The script for `python run.py rehearse`: a first draft that overclaims, then one that passes."""
from engine.runbook import load_all
from sample_company.make_data import PREV, WEEK
from tests.scripted import ScriptedClient

SEG = {"segment": "channel:paid_search", "from_day": "2026-11-17"}


def facts(company):
    t, p = load_all()["why-did-it-change"].tests, {"week": WEEK, "prev": PREV}
    return {**t["is_it_unusual"](company.db, **p), **t["rival_explanations"](company.db, segment=SEG["segment"], **p), "spend": {r["week_start"]: r["spend"] for r in company.files["sienna"]["rows"]}}


def client(company):
    f = facts(company)
    drop, share, left = abs(f["change_pct"]), f["share_of_change_pct"], f["left_over_pct"]
    saved = f["spend"][PREV] - f["spend"][WEEK]
    lost = -next(c for c in company.db.execute("SELECT SUM(CASE WHEN week_start=? THEN signups ELSE -signups END) FROM daily WHERE channel='paid_search' AND week_start IN (?,?)", (WEEK, WEEK, PREV)))[0]
    each = f"${saved / lost:.2f}"
    draft = {"conclusion": "campaign_paused", "segment": SEG["segment"],
             "headline": "Sign-ups fell because the paid search campaign was paused, which explains the entire drop.",
             "claims": [{"text": f"Sign-ups fell {drop}% on the week before.", "kind": "finding", "evidence": ["O1"]},
                        {"text": "Pausing paid search caused all of the drop.", "kind": "cause", "evidence": ["P1"]}],
             "for_the_decision": "Cut the budget.", "least_sure": "", "not_checked": ""}
    good = {**draft, "headline": f"Pausing the paid search campaign explains about {share}% of last week's drop in sign-ups",
            "recommendation": "keep",
            "for_the_decision": f"Keep it. Pausing saved {each} for each sign-up we lost, and a sign-up is worth $30 to us.",
            "claims": [{"text": f"Sign-ups fell {drop}%, from {f['signups_before']:,} to {f['signups_now']:,}.", "kind": "finding", "evidence": ["O1"]},
                       {"text": f"The campaign was paused on 17 November, and that accounts for {share}% of the drop.", "kind": "cause", "evidence": ["P1", "R1", "L1", "L2", "L3"]},
                       {"text": f"The pause saved ${saved:,} and lost {lost} sign-ups, so it saved {each} for each one lost.", "kind": "finding", "evidence": ["L5"]},
                       {"text": "The fall shows on both web and mobile, so it isn't one device.", "kind": "finding", "evidence": ["D3"]},
                       {"text": f"The other {left}% isn't explained.", "kind": "unknown", "evidence": ["L2"]},
                       {"text": f"Our figure for the week of 9 November is now {f['signups_before']:,}. The one sent earlier left out late sign-ups.", "kind": "history", "evidence": ["H-014", "D1"]}],
            "least_sure": "What happened to the rest of the drop.", "not_checked": "Whether the people who would have clicked the ad will find us another way."}
    design = {"title": "Keep paid search: each sign-up we lost was worth more than we saved", "takeaway": good["for_the_decision"], "breakdown": "by_channel",
              "mark_day": "2026-11-17", "mark_label": "Campaign paused", "big_number": "cost_per_signup", "why": "The split by channel makes the point at a glance."}
    q = lambda n: ("run_query", {"name": n})
    return ScriptedClient({
        "data": [[q("weekly_totals"), q("by_channel"), q("by_device"), q("by_day")], "The fall is mostly in paid search, from Tuesday 17 November."],
        "documents": [[("search_documents", {"words": "paid search campaign"}), ("search_history", {})], "A log says the main campaign was paused on 17 November."],
        "people": [[("ask_person", {"person": "sienna", "question": "Did anything change in paid search last week?"})], "Sienna says the campaign was paused on 17 November."],
        "visual": [[("submit_slide", {**design, "title": "The pause explains the entire drop"})], [("submit_slide", design)]],
        "lead": [[("submit_answer", draft)], [("run_test", {"name": "fair_comparison"}), ("run_test", {"name": "rival_explanations", **SEG}), ("run_test", {"name": "persistence", **SEG})],
                 [("request_data", {"person": "sienna", "question": "Sam is deciding whether to cut the budget. Could you share weekly paid search spend for the last four weeks?"})],
                 [("run_test", {"name": "value_for_money", **SEG})],
                 [("submit_answer", good)]]})
