import json
import logging
from pathlib import Path

from stlsplit.config import PegSpec, SplitConfig, SplitResult
from stlsplit.exporter import StlExporter


class FakeSolid:
    def __init__(self, extents):
        self.extents = extents

    def rotate(self, angles):
        return self

    def bounding_box(self):
        return (0.0, 0.0, 0.0, self.extents[0], self.extents[1], self.extents[2])

    def translate(self, vec):
        return FakeSolid(self.extents)

    def __add__(self, other):
        return FakeSolid((self.extents[0] + other.extents[0] + 4.0, max(self.extents[1], other.extents[1]), 6.0))


class FakeMesh:
    def __init__(self, extents):
        import numpy as np
        self.extents = np.asarray(extents, float)
        self.bounds = np.array([[0.0, 0.0, 0.0], self.extents])
        self.is_watertight = True

    def apply_translation(self, vec):
        pass

    def export(self, path):
        Path(path).write_text("solid fake\n", encoding="utf-8")


def test_exporter_warns_when_peg_sheet_exceeds_bed_and_documents_frame(tmp_path, monkeypatch, caplog):
    import stlsplit.exporter as mod
    monkeypatch.setattr(mod, "build_peg_solid", lambda w, d: (FakeSolid((40.0, w, w)), 40.0))
    monkeypatch.setattr(mod, "manifold_to_trimesh", lambda m: FakeMesh(m.extents))

    cfg = SplitConfig(input_path=Path("widget.stl"), bed_size=50.0)
    pegs = [PegSpec(0, 0, 0, 6.0, 6.9), PegSpec(10, 0, 0, 6.0, 6.9)]
    res = SplitResult(
        input_name="widget",
        scale=1.0,
        axis="z",
        cut_face_area=1000.0,
        top_half=FakeSolid((20.0, 20.0, 10.0)),
        bottom_half=FakeSolid((20.0, 20.0, 10.0)),
        pegs=pegs,
    )

    with caplog.at_level(logging.WARNING, logger="stlsplit.exporter"):
        StlExporter(cfg, tmp_path).export(res)

    assert any("pegs sheet" in rec.message for rec in caplog.records)
    report = json.loads((tmp_path / "widget_report.json").read_text(encoding="utf-8"))
    assert "coordinate_frame" in report
