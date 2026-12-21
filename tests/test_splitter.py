import pytest

from stlsplit.splitter import (
    CutError,
    FixedAxisStrategy,
    MaxAreaAxisStrategy,
    PegAwareAxisStrategy,
    SolidSplitter,
)


class FakeCrossSection:
    def __init__(self, width, height):
        self.width = width
        self.height = height

    def to_polygons(self):
        if self.width <= 0 or self.height <= 0:
            return []
        w, h = self.width / 2, self.height / 2
        return [[(-w, -h), (w, -h), (w, h), (-w, h)]]


class FakeManifold:
    def __init__(self, bbox=(4950, 4950, 0, 5050, 5050, 20), slice_dims=(10.0, 10.0), empty=False, tag="solid"):
        self._bbox = bbox
        self._slice_dims = slice_dims
        self._empty = empty
        self.tag = tag

    def transform(self, mat):
        return self

    def bounding_box(self):
        return self._bbox

    def slice(self, z):
        if z < self._bbox[2] or z > self._bbox[5]:
            return FakeCrossSection(0, 0)
        return FakeCrossSection(*self._slice_dims)

    def translate(self, vec):
        return self

    def is_empty(self):
        return self._empty

    def __xor__(self, other):
        return FakeManifold(bbox=self._bbox, slice_dims=self._slice_dims, empty=self._empty, tag=f"{self.tag}^box")


def test_fixed_axis_rejects_invalid_axis():
    with pytest.raises(ValueError):
        FixedAxisStrategy("q")


def test_max_area_picks_largest_and_ties_prefer_x(monkeypatch):
    areas = {"x": 50.0, "y": 50.0, "z": 10.0}
    monkeypatch.setattr(
        FixedAxisStrategy,
        "select",
        lambda self, s, o: (self.axis, areas[self.axis], s, 10.0),
    )
    axis, area, _, _ = MaxAreaAxisStrategy().select(FakeManifold(), 0.0)
    assert (axis, area) == ("x", 50.0)


def test_peg_aware_strategy_prefers_chunky_axis_over_thin_slice(monkeypatch):
    configs = {
        "x": (FakeManifold(bbox=(-100, -10, -5, 100, 10, 5), slice_dims=(20, 10)), 200.0, 0.0),
        "y": (FakeManifold(bbox=(-100, -5, -10, 100, 5, 10), slice_dims=(200, 10)), 2000.0, 0.0),
        "z": (FakeManifold(bbox=(-100, -10, -5, 100, 10, 5), slice_dims=(200, 20)), 4000.0, 0.0),
    }
    monkeypatch.setattr(
        FixedAxisStrategy,
        "select",
        lambda self, s, o: (self.axis, configs[self.axis][1], configs[self.axis][0], configs[self.axis][2]),
    )
    axis, _, _, _ = PegAwareAxisStrategy(peg_width=6.0, tolerance=0.15, wall_thickness=1.6).select(
        FakeManifold(), 0.0
    )
    assert axis == "y"


def test_peg_aware_strategy_falls_back_to_max_area_when_none_fit(monkeypatch):
    configs = {
        "x": (FakeManifold(bbox=(-4, -4, -100, 4, 4, 100), slice_dims=(8, 8)), 64.0, 0.0),
        "y": (FakeManifold(bbox=(-100, -4, -4, 100, 4, 4), slice_dims=(200, 8)), 1600.0, 0.0),
        "z": (FakeManifold(bbox=(-100, -4, -4, 100, 4, 4), slice_dims=(200, 8)), 1600.0, 0.0),
    }
    monkeypatch.setattr(
        FixedAxisStrategy,
        "select",
        lambda self, s, o: (self.axis, configs[self.axis][1], configs[self.axis][0], configs[self.axis][2]),
    )
    axis, area, _, _ = PegAwareAxisStrategy(peg_width=6.0, tolerance=0.15, wall_thickness=1.6).select(
        FakeManifold(), 0.0
    )
    assert (axis, area) == ("y", 1600.0)


def test_split_centers_cut_boxes_on_off_origin_model(monkeypatch):
    created_translations = []

    class RecordingCube:
        def __init__(self, size, center=False):
            self.size = size

        def translate(self, vec):
            created_translations.append(vec)
            return self

    import stlsplit.splitter as mod
    monkeypatch.setattr(mod.mf.Manifold, "cube", staticmethod(RecordingCube))

    solid = FakeManifold(bbox=(4950, 4950, 0, 5050, 5050, 20), slice_dims=(100.0, 100.0))
    cut = SolidSplitter(FixedAxisStrategy("z")).split(solid, offset=0.0)

    assert cut.axis == "z"
    assert cut.cut_face_area == 10000.0
    assert created_translations[0] == [4450.0, 4450.0, 10.0]
    assert created_translations[1] == [4450.0, 4450.0, -1090.0]


def test_split_raises_on_zero_area():
    with pytest.raises(CutError):
        SolidSplitter(FixedAxisStrategy("z")).split(FakeManifold(slice_dims=(0.0, 0.0)), offset=0.0)


def test_split_raises_on_empty_half(monkeypatch):
    class StubCube:
        def __init__(self, size, center=False):
            pass

        def translate(self, vec):
            return self

    import stlsplit.splitter as mod
    monkeypatch.setattr(mod.mf.Manifold, "cube", staticmethod(StubCube))
    with pytest.raises(CutError):
        SolidSplitter(FixedAxisStrategy("z")).split(FakeManifold(empty=True), offset=0.0)
