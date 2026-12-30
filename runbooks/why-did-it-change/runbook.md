---
name: why-did-it-change
title: Why did a metric change?
match: [why, drop, dropped, fall, fell, down, rise, rose, up, change, changed]

# Groups run one after another. Agents inside a group run at the same time.
stages: [[data, documents], [people]]
one_agent_unless: is_it_unusual

agents:
  data:
    prefix: D
    tools: [run_query]
    brief: >
      Find where the change is. Compare the weeks, then split by channel and by device,
      and look at the days. Report where the change sits and when it started.
      Don't guess at a cause.
  documents:
    prefix: R
    tools: [search_documents, search_history]
    brief: >
      Find company notes, industry headlines and past answers about anything that changed in or
      just before the period. Report what each one says and its date. Don't guess at a cause.
      A headline is about the industry. It is not evidence about this company.
  people:
    prefix: P
    tools: [ask_person, request_data]
    brief: >
      Read what the other agents found. Ask the one or two people most likely to know why.
      Ask short, factual questions that don't suggest an answer. If the request is a decision about
      spend, also use request_data to get the spend from whoever owns it, as a separate message.
  lead:
    prefix: L
    tools: [run_query, run_test, search_documents, search_history, ask_person, request_data, submit_answer]
    brief: >
      Answer the request. Decide what the evidence supports, run the tests it needs,
      and submit the answer. If the checks reject a draft, fix the problem, not the wording.
  visual:
    prefix: V
    tools: [submit_slide]
    brief: >
      Turn the checked answer into one slide the requester can put on screen in their meeting.
      Someone glancing at it should get the point in five seconds. Choose the title, the breakdown,
      the day to mark and the number to make big. The charts are drawn for you from the evidence.
      If the answer recommends something, lead with it. If it has a cost for each sign-up,
      make that the big number. Don't add anything the answer doesn't say, and keep its doubts.

# Each conclusion, and what must be true before anyone may state it.
conclusions:
  campaign_paused:   {tests: {fair_comparison: passed, rival_explanations: passed, persistence: passed}, backed_by: [document, person]}
  partner_ended:     {tests: {fair_comparison: passed, rival_explanations: passed, persistence: passed}, backed_by: [document, person]}
  signup_bug:        {tests: {fair_comparison: passed, rival_explanations: passed, persistence: passed}, backed_by: [document, person]}
  price_increase:    {tests: {fair_comparison: passed, rival_explanations: passed, persistence: passed}, backed_by: [document, person]}
  tracking_outage:   {tests: {fair_comparison: tracking_outage}}
  holiday:           {tests: {fair_comparison: holiday}}
  promotion_ended:   {tests: {fair_comparison: promotion_ended}}
  no_real_change:    {tests: {is_it_unusual: not_passed}}
  unknown:           {}
---

# Why did a metric change?

## Steps
1. **Is it real?** Run `is_it_unusual`. If the change is within the normal range, say so and stop.
2. **Is the comparison fair?** Run `fair_comparison`. Missing data, a holiday or a promotion
   in one week can create a drop that isn't there.
3. **Where is it?** Split by channel and by device, and by traffic and conversion.
4. **When did it start?** Look at the days.
5. **Why?** Read the notes and ask whoever owns that area.
6. **Is it really the cause?** Run `rival_explanations` and `persistence` on your suspect.
7. **How much does it explain?** Say the share. If something is left over, say that too.

8. **Answer the decision.** Finding the cause isn't enough if the requester has to choose something.
   If they're deciding about spend and it isn't in the tables, use `request_data` to ask whoever owns it,
   then run `value_for_money`. Recommend `keep` or `cut` only if that test supports it.
   Don't settle for "we can't say" while someone who would know hasn't been asked.

## Naming a segment
Tests take a segment: `channel:paid_search`, `channel:organic`, `channel:email`,
`channel:partners`, `device:web`, `device:mobile`, or `rate:conversion`.
A campaign or partner is a channel. A bug is usually a device. A price change is `rate:conversion`.

## Stop and ask a person when
- two pieces of evidence conflict and data can't settle it
- the only support for a cause is what someone said
