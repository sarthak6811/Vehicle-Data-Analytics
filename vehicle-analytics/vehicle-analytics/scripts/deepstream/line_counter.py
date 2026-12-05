"""Pure-Python virtual line counter (no DeepStream dependency, so it is unit-testable).

A vehicle is represented by one reference point per frame (bottom-centre of its bbox).
We remember on which side of the line each tracker ID was last seen; when the side flips
AND the point lies within the line segment, the vehicle has crossed. Every tracker ID is
counted at most once, which prevents double counting when a vehicle jitters around the line.
"""
from collections import OrderedDict
from typing import Optional, Tuple


class LineCounter:
    def __init__(self, p1: Tuple[float, float], p2: Tuple[float, float], max_tracks: int = 5000):
        self.p1, self.p2 = p1, p2
        self.max_tracks = max_tracks
        self._last_side: "OrderedDict[int, int]" = OrderedDict()
        self._counted: "OrderedDict[int, bool]" = OrderedDict()
        self.totals = {"in": 0, "out": 0}

    def _side(self, x: float, y: float) -> int:
        """Sign of the cross product: +1 / -1 for either side of the line, 0 if exactly on it."""
        (x1, y1), (x2, y2) = self.p1, self.p2
        cross = (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)
        return (cross > 0) - (cross < 0)

    def _within_segment(self, x: float, y: float) -> bool:
        (x1, y1), (x2, y2) = self.p1, self.p2
        dx, dy = x2 - x1, y2 - y1
        denom = dx * dx + dy * dy
        if denom == 0:
            return False
        t = ((x - x1) * dx + (y - y1) * dy) / denom
        return 0.0 <= t <= 1.0

    def update(self, obj_id: int, x: float, y: float) -> Optional[str]:
        """Feed one observation. Returns 'in' / 'out' exactly once when a crossing happens.

        Direction convention (image coords, y grows downward): 'in' = the point moved from the
        negative to the positive side of the cross product. For a left->right horizontal line that
        means moving DOWN the frame (towards the camera) = 'in', moving UP = 'out'.
        To flip the meaning, swap the two line endpoints (or the --line values).
        """
        side = self._side(x, y)
        if side == 0:
            return None
        prev = self._last_side.get(obj_id)
        self._last_side[obj_id] = side
        self._last_side.move_to_end(obj_id)
        while len(self._last_side) > self.max_tracks:
            self._last_side.popitem(last=False)

        if prev is None or prev == side or obj_id in self._counted:
            return None
        if not self._within_segment(x, y):
            return None

        self._counted[obj_id] = True
        while len(self._counted) > self.max_tracks:
            self._counted.popitem(last=False)
        direction = "in" if prev < 0 else "out"
        self.totals[direction] += 1
        return direction
