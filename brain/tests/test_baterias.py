from sapo.baterias import low, merge


def test_merge_keeps_the_lowest_of_each_device():
    items = [{"name": "Buds", "level": 90, "kind": "bluetooth"}, {"name": "Buds", "level": 15, "kind": "bluetooth"}, {"name": "Control 1", "level": 60, "kind": "control"}]
    got = merge(items)
    assert [(i["name"], i["level"]) for i in got] == [("Buds", 15), ("Control 1", 60)]
    assert low(got[0]) and not low(got[1])
