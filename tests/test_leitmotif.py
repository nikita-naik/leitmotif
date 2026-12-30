import copy
import email
import json

import pytest

from engine import checks
from engine.approvals import Autonomy, fingerprint, may_deliver
from engine.checks import outcome
from engine.evidence import Evidence
from engine.history import History, lesson_from
from engine.orchestrator import Orchestrator, load_settings, triage
from engine.runbook import ROOT, load_all, match
from evaluate.grade import grade
from evaluate.run_tests import evaluate
from evaluate.sweep import suspects_that_pass
from sample_company.make_data import CHANNELS, PREV, WEEK, build
from tests.rehearsal import client
from tests.scripted import ScriptedClient

BOOK = load_all()["why-did-it-change"]
CASES = {c["id"]: c for c in BOOK.cases()}
REQ = {"question": "Why did sign-ups drop last week?", "decision": "Budget", "metric": "signups", "week_start": WEEK}
YES = lambda a, e, mark: {"approved": True, "by": "test", "fingerprint": mark}


def go(tmp_path, approve=YES, scripted=None, case="demo", may=lambda *_: True, history=None):
    co = build(CASES[case])
    c = scripted or client(co)
    o = Orchestrator(c, load_settings(), BOOK, co, history or History(None, co.history), Autonomy(tmp_path / "a.json", 20), tmp_path / "run", approve, may)
    return o.handle(REQ, "T-1"), c


def test_full_run_blocks_the_overclaim_then_delivers(tmp_path):
    r, _ = go(tmp_path)
    assert r["status"] == "delivered" and len(r["drafts"]) == 2
    first = r["drafts"][0]["problems"]
    assert {"cause", "sources", "history"} <= {p["check"] for p in first} and r["drafts"][1]["problems"] == []
    assert any("explains everything" not in p["message"] and "rival_explanations" in p["message"] for p in first)
    mails = [email.message_from_bytes(p.read_bytes()) for p in sorted((tmp_path / "run/email").glob("*.eml"))]
    assert mails[1]["In-Reply-To"] == mails[0]["Message-ID"]
    assert [p.get_filename() for p in mails[1].walk() if p.get_filename()] == ["slide.pptx", "summary.md"]
    slack = [e for e in r["events"] if e["kind"] == "slack" and e["to"] == "Sam"]
    assert slack[-1]["attachments"] == ["slide.pptx", "summary.md"] and slack[-1]["text"] == r["events"][-1]["text"]
    assert grade(CASES["demo"], r) == "right"


def test_no_approval_means_no_delivery(tmp_path):
    r, _ = go(tmp_path, approve=lambda *_: None)
    assert r["status"] == "waiting for approval" and not (tmp_path / "run/outputs").exists()


def test_approval_covers_one_exact_answer(tmp_path):
    a, auto = {"headline": "x"}, Autonomy(tmp_path / "a.json", 20)
    d = {"approved": True, "by": "t", "fingerprint": fingerprint(a)}
    assert may_deliver(a, d, auto, "r")[0] and not may_deliver({"headline": "y"}, d, auto, "r")[0]


def test_autonomy_is_earned_and_lost(tmp_path):
    auto = Autonomy(tmp_path / "a.json", 20)
    for _ in range(19): auto.record("r", True)
    assert not auto.earned("r")
    auto.record("r", True)
    assert auto.earned("r") and may_deliver({}, None, auto, "r")[0]
    assert not may_deliver({}, None, auto, "r", external=True)[0] and not may_deliver({}, None, auto, "r", money=True)[0]
    auto.record("r", False, serious=True)
    assert not Autonomy(tmp_path / "a.json", 20).earned("r")


def test_a_rejection_overrides_earned_autonomy(tmp_path):
    auto = Autonomy(tmp_path / "a.json", 1)
    auto.record("r", True)
    assert not may_deliver({}, {"approved": False}, auto, "r")[0]


@pytest.mark.parametrize("cid", CASES)
def test_only_the_planted_cause_can_pass(cid):
    """For every case, try every cause on every segment and day. Only the truth gets through."""
    want = CASES[cid]["expected"]
    passed, _ = suspects_that_pass(CASES[cid], BOOK)
    assert passed == ({want.get("segment", want["conclusion"])} if want["conclusion"] != "unknown" else set())


def good(tmp_path):
    r, _ = go(tmp_path)
    ev = Evidence()
    ev.items = r["evidence"]
    return copy.deepcopy(r["answer"]), ev, build(CASES["demo"]).history


@pytest.mark.parametrize("change, expected", [
    (lambda a: a["claims"][0].update(text="Sign-ups fell 43%."), "doesn't match any number"),
    (lambda a: a["claims"][1].update(text="The campaign was paused on 3 October."), "date 3 Oct"),
    (lambda a: a["claims"][1].update(kind="finding", text="The pause caused the drop."), "marked 'finding'"),
    (lambda a: a["claims"][1].update(evidence=["P1"]), "rests only on what someone said"),
    (lambda a: a["claims"][0].update(evidence=["Z9"]), "doesn't exist"),
    (lambda a: a.update(headline="The pause explains the entire drop."), "explains everything"),
    (lambda a: a.update(segment="channel:organic"), "cite the result of rival_explanations"),
    (lambda a: a.update(conclusion="holiday"), "did not give the result"),
    (lambda a: a["claims"].pop(5), "On 16 November we said there were"),
    (lambda a: a["claims"].pop(3), "We learned this on 22 September"),
    (lambda a: a.update(claims=[]), "no claims"),
    (lambda a: a.update(recommendation="cut"), "doesn't support 'cut'"),
    (lambda a: a["claims"].pop(2), "needs a value_for_money result"),
])
def test_bad_answers_are_blocked(tmp_path, change, expected):
    a, ev, hist = good(tmp_path)
    assert checks.check(a, ev, BOOK, hist, {(11, 16), (11, 9)}) == []
    change(a)
    assert any(expected in p["message"] for p in checks.check(a, ev, BOOK, hist, {(11, 16), (11, 9)}))


@pytest.mark.parametrize("text, days", [
    ("from 17 to 22 November", {17, 22}), ("17–22 November", {17, 22}), ("between 17 and 22 November", {17, 22}), ("November 17 to 22", {17, 22}),
    ("November 16 and 22, 2026", {16, 22}), ("16, 17 and 18 November", {16, 17, 18}), ("17th to the 22nd of the month", {17, 22}), ("on Nov 17–22", {17, 22}),
    ("up on Monday the 16th, then down each day from the 17th to the 22nd", {16, 17, 22}), ("17 November 2026", {17})])
def test_dates_are_read_however_people_write_them(text, days):
    found, rest = checks.split_dates(text)
    assert {d for _, d in found} == days and not list(checks.numbers_in(rest))


@pytest.mark.parametrize("text, numbers", [
    ("Sign-ups fell 34% from 17 November", [34]), ("On November 17 and 45 sign-ups later", [45]), ("lost 316 sign-ups by 22 November", [316]),
    ("fell 12.5 and 22 November was quiet", [12.5]), ("Since November 17, 87% of the drop", [87]), ("$30 on the 17th", [30])])
def test_real_numbers_are_not_mistaken_for_dates(text, numbers):
    assert [n for n, *_ in checks.numbers_in(checks.split_dates(text)[1])] == numbers


def test_a_made_up_day_is_still_caught(tmp_path):
    a, ev, hist = good(tmp_path)
    a["claims"][1]["text"] = "The campaign was paused on the 3rd."
    assert any("the date 3 isn't" in p["message"] for p in checks.check(a, ev, BOOK, hist, {(11, 16), (11, 9)}))

def test_a_correction_changes_what_the_next_answer_must_do(tmp_path):
    a, ev, hist = good(tmp_path)
    new = {"id": "T-9", "lesson": lesson_from("Look at each channel by day first.", "campaign_paused", "channel_by_day"), "figures": {}}
    assert any("Look at each channel by day first." in p["message"] for p in checks.check(a, ev, BOOK, hist + [new], {(11, 16), (11, 9)}))


def test_corrections_are_saved_and_shown_to_the_next_agent(tmp_path):
    path, co = tmp_path / "h.json", build(CASES["demo"])
    no = lambda a, e, m: {"approved": False, "by": "t", "fingerprint": m, "lesson": lesson_from("Check the weather too.", a["conclusion"])}
    r, _ = go(tmp_path, approve=no, history=History(path, co.history))
    assert r["status"] == "sent back"
    _, c = go(tmp_path, history=History(path, co.history))
    lead = next(kw for role, _, kw in c.seen if role == "lead")
    visual = next(kw for role, _, kw in c.seen if role == "visual")
    assert all("Check the weather too." in kw["messages"][0]["content"] for kw in (lead, visual))


def test_agents_cannot_message_outsiders_or_skip_the_analyst(tmp_path):
    co = build(CASES["demo"])
    c = client(co)
    c.scripts["people"] = [[("ask_person", {"person": "agency", "question": "Hi?"}), ("ask_person", {"person": "sienna", "question": "Hi?"})], "No replies."]
    c.scripts["lead"] = [c.scripts["lead"][0]] * 3
    r, _ = go(tmp_path, scripted=c, may=lambda *_: False, approve=lambda *_: None)
    why = [e["why"] for e in r["events"] if e["kind"] == "refused"]
    assert len(why) == 2 and "outside the company" in why[0] and "didn't approve" in why[1]


def test_three_bad_drafts_go_to_a_person(tmp_path):
    co = build(CASES["demo"])
    c = client(co)
    c.scripts["lead"] = [c.scripts["lead"][0]] * 3
    r, _ = go(tmp_path, scripted=c)
    assert r["status"] == "needs a person" and r["answer"] is None


def test_one_agent_when_nothing_happened(tmp_path):
    ans = {"conclusion": "no_real_change", "headline": "Sign-ups didn't really drop.", "least_sure": "", "not_checked": "",
           "claims": [{"text": "The change is within the normal range.", "kind": "finding", "evidence": ["O1"]}]}
    slide = {"title": "Sign-ups held steady last week", "takeaway": "Nothing here calls for a change.", "breakdown": "by_device", "mark_day": "", "mark_label": "",
             "big_number": "total_change", "why": "There is no single driver to show."}
    r, c = go(tmp_path, scripted=ScriptedClient({"lead": [[("submit_answer", ans)]], "visual": [[("submit_slide", slide)]]}), case="nothing-happened")
    assert {role for role, *_ in c.seen} == {"lead", "visual"} and grade(CASES["nothing-happened"], r) == "right"


def test_triage():
    co = build(CASES["demo"])
    assert triage(REQ, BOOK, co)[0] == "accept"
    assert triage({**REQ, "decision": ""}, BOOK, co)[0] == "return"
    assert triage({**REQ, "week_start": "2026-11-18"}, BOOK, co)[0] == "return"
    assert triage({**REQ, "week_start": "2026-11-23"}, BOOK, co)[0] == "hold"
    assert match("Please order more coffee", {BOOK.name: BOOK}) is None


def test_agents_never_see_the_planted_answer(tmp_path):
    _, c = go(tmp_path)
    sent = json.dumps([[s, k["messages"][0]["content"]] for _, s, k in c.seen])
    assert "expected" not in sent and '"plant"' not in sent and "cases.yaml" not in sent


def test_evaluation_scores_and_reports(tmp_path):
    auto = Autonomy(tmp_path / "a.json", 20)
    rows = evaluate(client(build(CASES["demo"])), load_settings(), BOOK, auto, 1, tmp_path / "results.md", tmp_path / "runs")
    assert rows[0][3] == "right" and auto.streak(BOOK.name) == 1 and "1 right, 0 wrong" in (tmp_path / "results.md").read_text()


def test_grading():
    r = lambda c, s=None: {"answer": {"conclusion": c, "segment": s}}
    assert grade(CASES["demo"], r("campaign_paused", "channel:paid_search")) == "right"
    assert grade(CASES["demo"], r("campaign_paused", "channel:email")) == "wrong"
    assert grade(CASES["demo"], r("unknown")) == "didn't know" == grade(CASES["demo"], {"answer": None})
    assert grade(CASES["unknown-1"], r("unknown")) == "right" and grade(CASES["unknown-1"], r("holiday")) == "wrong"


def test_silence_from_a_colleague_is_not_support(tmp_path):
    a, ev, hist = good(tmp_path)
    ev.items["P1"].update(kind="no_reply")
    ev.items["R1"].update(kind="nothing_found")
    assert any("cite something from a document or person" in p["message"] for p in checks.check(a, ev, BOOK, hist, {(11, 16), (11, 9)}))


def test_page_is_built_from_a_run_and_every_bad_claim_is_blocked(tmp_path):
    from demo.build_page import build_page
    go(tmp_path)
    page = build_page(tmp_path / "run/run.json", load_settings(), BOOK, Autonomy(tmp_path / "b.json", 20), tmp_path / "index.html").read_text()
    data = json.loads(page.split('type="application/json">')[1].split("</script>")[0])
    assert len(data["tries"]) == 4 and all(t["problems"] for t in data["tries"])


def test_the_slide_only_uses_checked_numbers_and_has_editable_charts(tmp_path):
    from pptx import Presentation
    r, _ = go(tmp_path)
    s = Presentation(tmp_path / "run/outputs/slide.pptx").slides[0]
    charts = [x.chart for x in s.shapes if x.has_chart]
    days = next(e["content"] for e in r["evidence"].values() if e["source"] == "by_day")
    assert s.shapes.title.text == r["answer"]["slide"]["title"] and len(charts) == 1
    base, lost = (list(x.values) for x in charts[0].plots[0].series)
    assert base == [d["signups_now"] for d in days] and lost == [max(0, d["signups_before"] - d["signups_now"]) for d in days]


@pytest.mark.parametrize("cid", ["bug-web", "price-1", "holiday-1", "nothing-happened"])
def test_a_slide_can_be_drawn_for_other_kinds_of_answer(cid, tmp_path):
    from tools import slide
    co, ev = build(CASES[cid]), Evidence()
    for q in ("by_day", "by_channel", "by_device"):
        cur = co.db.execute(BOOK.queries[q], {"week": WEEK, "prev": PREV})
        ev.add("O", "data", q, [dict(zip([c[0] for c in cur.description], row)) for row in cur.fetchall()])
    want = CASES[cid]["expected"]
    f = slide.facts(REQ, {"headline": "A title", "conclusion": want["conclusion"], "segment": want.get("segment"), "for_the_decision": "Wait <a week>."}, ev)
    assert "&lt;a week&gt;" in slide.svg(f)
    slide.pptx(f, tmp_path / "s.pptx")


def test_the_visual_agent_cannot_overclaim(tmp_path):
    r, _ = go(tmp_path)
    tries = [e for e in r["events"] if e["kind"] == "design"]
    assert "explains everything" in tries[0]["problems"][0]["message"] and tries[1]["problems"] == []


@pytest.mark.parametrize("change, expected", [({"title": "Sign-ups fell 44%"}, "44%"), ({"mark_day": "2026-12-25"}, "isn't one of the days"), ({"takeaway": "x" * 200}, "under 130"), ({"title": ""}, "needs a title")])
def test_bad_slides_are_blocked(tmp_path, change, expected):
    a, ev, _ = good(tmp_path)
    days = [d["day"] for e in ev.items.values() if e["source"] == "by_day" for d in e["content"]]
    assert checks.check_slide(a["slide"], a, ev, days) == []
    assert any(expected in p["message"] for p in checks.check_slide({**a["slide"], **change}, a, ev, days))


def test_a_failed_design_falls_back_to_the_answers_own_words(tmp_path):
    co = build(CASES["demo"])
    c = client(co)
    c.scripts["visual"] = [c.scripts["visual"][0]] * 3
    r, _ = go(tmp_path, scripted=c)
    assert r["status"] == "delivered" and r["answer"]["slide"] == {}


def test_approval_covers_the_slide_too(tmp_path):
    a, *_ = good(tmp_path)
    assert fingerprint(a) != fingerprint({**a, "slide": {**a["slide"], "title": "Something else"}})


def test_people_never_see_ticket_numbers(tmp_path):
    r, _ = go(tmp_path)
    shown = [p["message"] for e in r["events"] if e["kind"] == "blocked" for p in e["problems"]]
    assert shown and not any("H-0" in m for m in shown)
    assert "H-0" not in (tmp_path / "run/outputs/summary.md").read_text() and any("H-014" in p.get("fix", "") for p in r["drafts"][0]["problems"])


def test_a_repeated_demo_cannot_look_up_its_own_answer(tmp_path):
    path, co = tmp_path / "h.json", build(CASES["demo"])
    go(tmp_path, history=History(path, co.history, lessons_only=True))
    again = History(path, co.history, lessons_only=True)
    assert len(again.items) == 3 and [h["id"] for h in again.related(BOOK.name, "signups")] == ["H-011", "H-014"]


def test_scoring_twice_does_not_double_the_streak(tmp_path):
    auto = Autonomy(tmp_path / "a.json", 20)
    for _ in range(2):
        evaluate(client(build(CASES["demo"])), load_settings(), BOOK, auto, 1, tmp_path / "results.md", tmp_path / "runs")
    assert auto.streak(BOOK.name) == 1


def test_topping_up_the_score_adds_new_kinds_and_keeps_the_old(tmp_path):
    auto, args = Autonomy(tmp_path / "a.json", 20), (tmp_path / "results.md", tmp_path / "runs")
    evaluate(client(build(CASES["demo"])), load_settings(), BOOK, auto, 1, *args)
    c = ScriptedClient({"lead": [[("submit_answer", {"conclusion": "unknown", "headline": "We don't know.", "least_sure": "", "not_checked": "",
        "claims": [{"text": "Nothing explains it.", "kind": "unknown", "evidence": []}]})]], "data": ["-"], "documents": ["-"], "people": ["-"]})
    rows = evaluate(c, load_settings(), BOOK, auto, None, *args, more=1)
    assert len(rows) == 2 and rows[0][0] == "demo" and rows[1][1] != "campaign_paused" and auto.streak(BOOK.name) == 0


def test_a_colleague_does_not_repeat_the_same_answer(tmp_path):
    c = client(build(CASES["demo"]))
    ask = ("ask_person", {"person": "sienna", "question": "What changed?"})
    c.scripts["people"] = [[ask], [ask], "Done."]
    r, _ = go(tmp_path, scripted=c)
    said = [e["text"] for e in r["events"] if e["kind"] == "slack" and e["who"] == "Sienna" and not e.get("topic")]
    assert len(said) == 2 and said[0] != said[1]


def test_value_for_money_needs_spend_from_the_person_who_has_it(tmp_path):
    co = build(CASES["demo"])
    args = dict(week=WEEK, prev=PREV, segment="channel:paid_search")
    with pytest.raises(ValueError, match="request_data"):
        BOOK.tests["value_for_money"](co.db, **args)
    r, _ = go(tmp_path)
    v = next(e["content"] for e in r["evidence"].values() if e["source"] == "value_for_money")
    assert v["passed"] and v["saved_per_signup_lost"] == round((v["spend_before"] - v["spend_now"]) / v["signups_lost"], 2)
    sent = [e for e in r["events"] if e["kind"] == "slack" and e.get("topic") == "data"]
    first = next(e["text"] for e in r["events"] if e["kind"] == "slack" and e.get("to") == "Sienna")
    assert first.startswith("Hi Sienna, I'm Leit, running an exploratory analysis for Sam") and sent[0]["text"].startswith("Hi again Sienna, it's Leit")
    assert [e["who"] for e in sent] == ["Leitmotif", "Sienna"] and sent[1]["attachments"] == ["paid-search-spend.csv"]


def test_a_pause_that_saved_more_than_it_cost_supports_cutting(tmp_path):
    co = build(CASES["demo"])
    co.db.execute("INSERT INTO spend VALUES(?, 'paid_search', 40000), (?, 'paid_search', 15000)", (PREV, WEEK))
    v = BOOK.tests["value_for_money"](co.db, week=WEEK, prev=PREV, segment="channel:paid_search")
    assert not v["passed"] and v["saved_per_signup_lost"] > 30


def test_the_analyst_approves_the_whole_message_including_the_introduction(tmp_path):
    seen = []
    go(tmp_path, may=lambda name, text: seen.append(text) or True)
    assert seen and all("Leit" in t and "Sam" in t for t in seen)


def test_asking_for_spend_gets_the_file_whichever_way_it_is_asked(tmp_path):
    c = client(build(CASES["demo"]))
    c.scripts["people"] = [[("ask_person", {"person": "sienna", "question": "What was paid search spend each week?"})], "Got it."]
    r, _ = go(tmp_path, scripted=c)
    assert r["evidence"]["P1"]["kind"] == "data" and r["evidence"]["P1"]["content"][0]["spend"] > 0


def test_people_are_asked_questions_not_sent_orders(tmp_path):
    c = client(build(CASES["demo"]))
    c.scripts["people"] = [[("request_data", {"person": "sienna", "question": "Paid search spend for the week of 9 November."})],
                           [("request_data", {"person": "sienna", "question": "Could you share paid search spend by week?"})], "Got it."]
    r, _ = go(tmp_path, scripted=c)
    assert any("question mark" in e["why"] for e in r["events"] if e["kind"] == "refused")
    asked = [e["text"] for e in r["events"] if e["kind"] == "slack" and e["to"] == "Sienna"]
    assert asked[0].startswith("Hi Sienna, I'm Leit") and all(t.endswith("?") for t in asked)
