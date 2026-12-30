"""Scores an answer against the planted cause."""


def grade(case, result):
    """right, wrong, or didn't know. Only a wrong answer is a serious error."""
    want, got = case["expected"], result["answer"]
    if got is None or (got["conclusion"] == "unknown" and want["conclusion"] != "unknown"):
        return "didn't know"
    same = got["conclusion"] == want["conclusion"]
    if same and want.get("segment"): same = got.get("segment") == want["segment"]
    return "right" if same else "wrong"
