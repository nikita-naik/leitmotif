# Write your own runbook

1. Copy `runbooks/_template` and rename the folder. Folders that start with `_` are ignored.
2. In `runbook.md`, write the steps as you'd explain them to a new analyst. Fill in the settings at the top.
3. Put the queries agents may run in `queries/`. They can't run anything else.
4. In `causal_tests.py`, write the tests a conclusion must pass. This is the part to think hardest about.
5. In `runbook.md`, list every allowed conclusion and the tests it needs. Always allow `unknown`.
6. Add at least 20 cases with known answers to `tests/cases.yaml`.

**What the engine assumes today.** It compares one week with the week before. A runbook about
something else, or one that uses a new data source, needs a small change in `engine/orchestrator.py`
or `tools/toolbox.py`. The evaluation command also runs only the first runbook for now.
