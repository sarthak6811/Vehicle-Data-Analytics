import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from line_counter import LineCounter

LINE = ((0, 100), (200, 100))  # horizontal, left -> right


def test_down_is_in_and_counted_once():
    c = LineCounter(*LINE)
    assert c.update(1, 50, 80) is None
    assert c.update(1, 50, 120) == "in"
    # jitter back and forth must not recount
    assert c.update(1, 50, 90) is None
    assert c.update(1, 50, 110) is None
    assert c.totals == {"in": 1, "out": 0}


def test_up_is_out():
    c = LineCounter(*LINE)
    c.update(2, 50, 120)
    assert c.update(2, 50, 80) == "out"


def test_outside_segment_not_counted():
    c = LineCounter(*LINE)
    c.update(3, 500, 80)
    assert c.update(3, 500, 120) is None


def test_no_crossing_no_count():
    c = LineCounter(*LINE)
    for y in (10, 20, 30, 40):
        assert c.update(4, 50, y) is None


def test_multiple_vehicles():
    c = LineCounter(*LINE)
    for vid, x in ((10, 20), (11, 80), (12, 150)):
        c.update(vid, x, 50)
        assert c.update(vid, x, 150) == "in"
    assert c.totals["in"] == 3
