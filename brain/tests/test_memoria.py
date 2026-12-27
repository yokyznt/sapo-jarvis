import pytest

from sapo.energia import commit, shortage
from sapo.notch import NotchFeed

GB = 2**30


@pytest.mark.parametrize(("used", "limit", "warned", "short"), [(89, 91, False, True), (80, 91, False, False), (84, 91, True, True), (60, 91, True, False), (14, 16, False, True)])
def test_shortage(used, limit, warned, short):
    assert shortage(used * GB, limit * GB, warned) is short


def test_reads_this_machine():
    now = commit()
    assert now is None or 0 < now[0] <= now[1]


async def test_warns_once_with_the_culprit_and_again_after_recovering(tmp_path):
    said = []

    async def send(msg):
        said.append(msg)

    feed = NotchFeed(send, home=tmp_path)
    feed.leaker = lambda: ("MaonoAiServices", 320_000)
    for used in (89, 90, 60, 90):
        feed.commit = lambda used=used: (used * GB, 91 * GB)
        await feed.step_memory()
    alerts = [m for m in said if m["type"] == "notch_alert"]
    assert len(alerts) == 2 and "MaonoAiServices" in alerts[0]["text"]
