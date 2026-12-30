"""Fixed tests. Each returns a dict with "passed" and the numbers behind it."""


def my_test(db, week, prev, segment=None, from_day=None):
    return {"passed": False, "segment": segment}


TESTS = {"my_test": my_test}
