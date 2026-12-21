from stlsplit.mesh_loader import _combine_nested_solids


class BoxSolid:
    """Axis-aligned box manifold fake supporting volume, bbox, union, diff, intersect."""

    def __init__(self, bounds, extra=None):
        self.bounds = tuple(float(v) for v in bounds)
        self.ops = list(extra) if extra else [("+", self.bounds)]

    def _box_vol(self, b):
        return max(0.0, b[3] - b[0]) * max(0.0, b[4] - b[1]) * max(0.0, b[5] - b[2])

    def volume(self):
        return sum((1.0 if s == "+" else -1.0) * self._box_vol(b) for s, b in self.ops)

    def bounding_box(self):
        return self.bounds

    def __xor__(self, other):
        a, b = self.bounds, other.bounds
        inter = (
            max(a[0], b[0]), max(a[1], b[1]), max(a[2], b[2]),
            min(a[3], b[3]), min(a[4], b[4]), min(a[5], b[5]),
        )
        return BoxSolid(inter)

    def __add__(self, other):
        return BoxSolid(self.bounds, self.ops + other.ops)

    def __sub__(self, other):
        flipped = [("-" if s == "+" else "+", b) for s, b in other.ops]
        return BoxSolid(self.bounds, self.ops + flipped)


def test_combine_nested_solids_preserves_hollow_cavity():
    outer = BoxSolid((0, 0, 0, 60, 60, 60))   # 216,000
    inner = BoxSolid((10, 10, 10, 50, 50, 50))  # 64,000
    combined, subtracted = _combine_nested_solids([inner, outer])
    assert subtracted == 1
    assert combined.volume() == 216000.0 - 64000.0


def test_combine_nested_solids_handles_russian_doll_nesting():
    outer = BoxSolid((0, 0, 0, 60, 60, 60))     # 216,000
    cavity = BoxSolid((5, 5, 5, 55, 55, 55))    # 125,000
    core = BoxSolid((20, 20, 20, 40, 40, 40))   # 8,000
    combined, subtracted = _combine_nested_solids([core, outer, cavity])
    assert subtracted == 1
    assert combined.volume() == 216000.0 - 125000.0 + 8000.0


def test_combine_nested_solids_unions_non_nested_shells():
    left = BoxSolid((0, 0, 0, 20, 20, 20))
    right = BoxSolid((15, 0, 0, 35, 20, 20))
    combined, subtracted = _combine_nested_solids([left, right])
    assert subtracted == 0
    assert combined.volume() == 16000.0


def test_combine_nested_solids_deduplicates_coincident_shells():
    a = BoxSolid((0, 0, 0, 20, 20, 20))
    b = BoxSolid((0, 0, 0, 20, 20, 20))
    combined, subtracted = _combine_nested_solids([a, b])
    assert subtracted == 0
    assert combined.volume() == 8000.0
