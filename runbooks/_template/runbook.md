---
name: my-runbook
title: The question this answers
match: [words, people, use, when, they, ask]   # two must appear for this runbook to be chosen

stages: [[data, documents], [people]]          # groups run in order; agents in a group run together

agents:                                        # every runbook needs a lead with submit_answer
  data:      {prefix: D, tools: [run_query], brief: What to look for in the data.}
  documents: {prefix: R, tools: [search_documents, search_history], brief: What to look for in notes.}
  people:    {prefix: P, tools: [ask_person], brief: Who to ask and what about.}
  lead:      {prefix: L, tools: [run_query, run_test, search_documents, search_history, ask_person, submit_answer], brief: How to reach an answer.}

conclusions:                                   # everything the answer may conclude, and what it must prove
  example_cause: {tests: {my_test: passed}, backed_by: [document, person]}
  unknown: {}                                  # always allow this one
---

# The question this answers

## Steps
Write what a careful analyst would do, in order.

## Stop and ask a person when
Write the moments where judgment matters.
