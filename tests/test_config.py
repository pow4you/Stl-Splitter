from pathlib import Path
import pytest

from stlsplit.config import PegSpec, SplitConfig


def test_split_config_defaults():
    cfg = SplitConfig(input_path=Path("part.stl"))
    assert cfg.axis == "auto"
    assert cfg.peg_width == 6.0
    assert cfg.tolerance == 0.15
    assert cfg.bed_size == 256.0


def test_split_config_allows_fit_mm_with_default_scale():
    cfg = SplitConfig(input_path=Path("part.stl"), fit_mm=120.0)
    assert cfg.fit_mm == 120.0
    assert cfg.scale == 1.0


@pytest.mark.parametrize(
    "kwargs",
    [
        {"axis": "w"},
        {"scale": 0},
        {"scale": -1.0},
        {"scale": float("nan")},
        {"scale": float("inf")},
        {"scale": 2.0, "fit_mm": 100.0},
        {"fit_mm": 0},
        {"fit_mm": float("nan")},
        {"fit_mm": float("inf")},
        {"offset": float("nan")},
        {"offset": float("-inf")},
        {"peg_width": -2},
        {"peg_width": float("nan")},
        {"tolerance": -0.01},
        {"tolerance": float("inf")},
        {"wall_thickness": 0},
        {"wall_thickness": float("nan")},
        {"depth_ratio": 0},
        {"depth_ratio": float("inf")},
        {"max_pegs": -1},
        {"spacing": 0},
        {"spacing": float("nan")},
        {"bed_size": -10},
        {"bed_size": float("inf")},
    ],
)
def test_split_config_validation(kwargs):
    with pytest.raises(ValueError):
        SplitConfig(input_path=Path("part.stl"), **kwargs)


def test_peg_spec_to_report_dict():
    peg = PegSpec(x=1.234, y=-5.678, angle_deg=45.16, width=6.0, depth=6.9)
    assert peg.to_report_dict(tolerance=0.15) == {
        "x": 1.23,
        "y": -5.68,
        "angle_deg": 45.2,
        "width_mm": 6.0,
        "socket_mm": 6.3,
        "socket_depth_mm": 6.9,
        "peg_length_mm": 13.3,
    }
