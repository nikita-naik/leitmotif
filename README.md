# Leitmotif

AI agents that handle the requests that keep coming back.

Someone asks "Why did sign-ups drop last week?" Agents check the data, read the notes and ask the
person who would know. Then fixed code tries to prove the answer wrong. Nothing is sent until a person
approves it, or until that type of request has earned the right to go out alone.

**[Watch it work at leitmotif.info](https://leitmotif.info).** The demo replays a real saved run, then lets you try to
sneak a wrong answer past the checks.

Everything here is about Halfstep, a made-up company that sells online piano lessons.

## Try it

```
pip install -r requirements.txt
python run.py rehearse              # no AI key needed: a scripted stand-in shows the engine working
export ANTHROPIC_API_KEY=...        # your own key
python run.py demo                  # a real model does the work, and you approve the answer
python run.py evaluate --cases 3    # score a real model on requests with known answers
python run.py page                  # build demo/index.html from your latest demo run, with a copy in site/ to upload
pip install pytest && pytest        # run the tests, no AI key needed
```

Real runs cost money. Set a spending limit on your key, start with `demo`, and check the token count
it prints before you run all 20 cases.

## How it works

1. **Ask.** Someone calls @Leitmotif in Slack and says what decision the answer is for. It's accepted, returned or put on hold.
2. **Work.** `orchestrator.md` says how requests are run. A runbook says how to do one type of request.
   If the tables don't have what the decision needs, agents ask the person who does.
   Several agents work at once when the request needs it, and a lead agent combines what they find.
3. **Check.** Fixed code tests every draft. A failed draft goes back with the reasons.
   A visual agent then designs the slide. Its words are checked too, and code draws the charts from the evidence.
4. **Approve.** A yes covers one exact answer. If the answer changes, the yes is void.
5. **Deliver.** A slide ready for the meeting goes out on the request's Slack thread and email thread, one of each. It opens in PowerPoint, with charts
   people can edit and a summary of the evidence behind it. The analyst sees the slide before approving.

## What gets blocked

| Check | Blocks |
|---|---|
| Sources | A claim with no evidence, or one that rests only on what someone said |
| Numbers | A number or date that isn't in the evidence cited |
| Causes | A cause that hasn't passed three tests: is the comparison fair, does anything else explain it, and does it last |
| Money | Advice to keep or cut spending that the numbers don't support |
| History | An answer that contradicts a past one without saying so, or ignores a lesson from a past mistake |

## Earned autonomy

Every runbook starts with a person approving each answer. After 20 correct in a row it no longer needs
approval. One wrong answer takes that away. Contacting anyone outside the company always needs a person.

## How we know it works

Halfstep's problems are planted, so the true cause of each one is known. There are 20 cases, including
two where the honest answer is "we don't know." Agents never see the answers.
`python run.py evaluate` writes your scores to [evaluate/results.md](evaluate/results.md), misses included.
Our own score so far: 3 of the 20 run, 3 right, 0 wrong (29 December 2026). The other 17 haven't been run with a real model.

The checks are tested on all 20, with no AI involved: `evaluate/sweep.py` tries every suspect in every case,
and only the planted one gets through.

## Limits

- **Made-up data is easier than real data.** A good score here is a reason to test it for real, not proof.
- **Slack, email and colleagues are simulated.** Emails are saved as `.eml` files, and colleagues reply at once.
- **The checks read numbers and wording, not meaning.** They confirm a document was cited, not that it's
  relevant. That's one reason a person approves.
- **Not built yet:** pausing for hours while waiting for a reply, follow-up questions, watching for changes,
  and turning corrections into suggested runbook edits. Corrections are saved and shown to later agents.

The run shown in the demo is in [runs/](runs/), with every message, query and blocked draft.
To add a type of request, see [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

[Apache 2.0](LICENSE). Made by [Nikita Naik](https://www.linkedin.com/in/nikitanaikuk/).
