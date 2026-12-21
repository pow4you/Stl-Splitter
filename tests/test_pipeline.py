import logging
from pathlib import Path

from stlsplit.config import CutResult, PegSpec, SplitConfig
from stlsplit.pipeline import SplitPipeline
from stlsplit.splitter import MaxAreaAxisStrategy, PegAwareAxisStrategy


class DummySolid:
    def __init__(self, name, height=10.0):
        self.name = name
        self.height = height

    def bounding_box(self):
        return (0.0, 0.0, 0.0, 20.0, 20.0, self.height)

    def __sub__(self, other):
        return DummySolid(f"{self.name}-socket", self.height)


class FakeLoader:
    def load(self, path, scale, fit_mm):
        return DummySolid("raw"), 2.0


class FakeSplitter:
    def __init__(self, height=10.0):
        self.height = height

    def split(self, solid, offset):
        return CutResult(
            axis="z",
            cut_face_area=500.0,
            top_half=DummySolid("top", self.height),
            bottom_half=DummySolid("bottom", self.height),
        )


class FakePlanner:
    def __init__(self, pegs):
        self.pegs = pegs
        self.called = False

    def plan(self, top, bottom):
        self.called = True
        return list(self.pegs)


class FakeExporter:
    def __init__(self, captured):
        self.captured = captured

    def export(self, result):
        self.captured.append(result)


def test_pipeline_carves_sockets_before_returning_and_exporting(monkeypatch):
    import stlsplit.pipeline as mod
    monkeypatch.setattr(mod, "create_oriented_box", lambda *args: "box")

    cfg = SplitConfig(input_path=Path("widget.stl"))
    captured = []
    peg = PegSpec(1.0, 2.0, 0.0, 6.0, 6.9)
    planner = FakePlanner([peg])

    result = SplitPipeline(
        cfg,
        loader=FakeLoader(),
        splitter=FakeSplitter(),
        peg_planner=planner,
        exporter_factory=lambda c, o: FakeExporter(captured),
    ).run()

    assert planner.called is True
    assert result.top_half.name == "top-socket"
    assert result.bottom_half.name == "bottom-socket"
    assert captured[0] is result


def test_pipeline_selects_expected_default_axis_strategy():
    p_auto = SplitPipeline(SplitConfig(input_path=Path("w.stl")))
    assert isinstance(p_auto.splitter.strategy, PegAwareAxisStrategy)

    p_no_pegs = SplitPipeline(SplitConfig(input_path=Path("w.stl"), no_pegs=True))
    assert isinstance(p_no_pegs.splitter.strategy, MaxAreaAxisStrategy)

    p_zero_pegs = SplitPipeline(SplitConfig(input_path=Path("w.stl"), max_pegs=0))
    assert isinstance(p_zero_pegs.splitter.strategy, MaxAreaAxisStrategy)

    p_tiny_peg = SplitPipeline(SplitConfig(input_path=Path("w.stl"), peg_width=1.0))
    assert isinstance(p_tiny_peg.splitter.strategy, MaxAreaAxisStrategy)


def test_pipeline_max_pegs_zero_skips_planner_and_warning(caplog):
    cfg = SplitConfig(input_path=Path("widget.stl"), max_pegs=0)
    planner = FakePlanner([PegSpec(0.0, 0.0, 0.0, 6.0, 6.9)])
    with caplog.at_level(logging.WARNING, logger="stlsplit.pipeline"):
        result = SplitPipeline(
            cfg,
            loader=FakeLoader(),
            splitter=FakeSplitter(),
            peg_planner=planner,
            exporter_factory=lambda c, o: FakeExporter([]),
        ).run()

    assert planner.called is False
    assert result.pegs == []
    assert not caplog.records


def test_pipeline_thin_half_warns_about_thickness_not_peg_width(caplog):
    cfg = SplitConfig(input_path=Path("widget.stl"), peg_width=6.0, wall_thickness=1.6)
    with caplog.at_level(logging.WARNING, logger="stlsplit.pipeline"):
        SplitPipeline(
            cfg,
            loader=FakeLoader(),
            splitter=FakeSplitter(height=2.5),
            peg_planner=FakePlanner([]),
            exporter_factory=lambda c, o: FakeExporter([]),
        ).run()

    assert any("too thin for any socket" in rec.message for rec in caplog.records)


def test_pipeline_small_peg_width_does_not_emit_thin_wall_warning(caplog):
    cfg = SplitConfig(input_path=Path("widget.stl"), peg_width=1.0)
    with caplog.at_level(logging.INFO, logger="stlsplit.pipeline"):
        SplitPipeline(
            cfg,
            loader=FakeLoader(),
            splitter=FakeSplitter(),
            peg_planner=FakePlanner([]),
            exporter_factory=lambda c, o: FakeExporter([]),
        ).run()

    assert not any("walls too thin" in rec.message for rec in caplog.records)
    assert any("below minimum" in rec.message for rec in caplog.records)
