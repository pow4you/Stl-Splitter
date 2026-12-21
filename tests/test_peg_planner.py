from pathlib import Path
import numpy as np
from shapely.geometry import Polygon

from stlsplit.config import PegSpec, SplitConfig
from stlsplit.peg_planner import PegPlanner


def test_compute_peg_levels_respects_min_width():
    cfg = SplitConfig(input_path=Path("p.stl"), peg_width=3.0, depth_ratio=1.2)
    levels = PegPlanner(cfg)._compute_peg_levels()
    assert levels == [(3.0, 3.6), (2.49, 3.0), (2.01, 3.0)]


def test_compute_peg_levels_adapts_depth_for_thin_half():
    cfg = SplitConfig(input_path=Path("p.stl"), peg_width=6.0, wall_thickness=1.6)
    levels = PegPlanner(cfg)._compute_peg_levels(max_available_depth=2.4)
    assert levels
    assert all(depth == 2.4 for _, depth in levels)


def test_compute_peg_levels_returns_empty_when_too_thin_even_for_adaptive():
    cfg = SplitConfig(input_path=Path("p.stl"), peg_width=6.0, wall_thickness=1.6)
    assert PegPlanner(cfg)._compute_peg_levels(max_available_depth=1.0) == []


def test_local_angle_returns_zero_for_isotropic_cluster():
    planner = PegPlanner(SplitConfig(input_path=Path("p.stl")))
    angles = np.linspace(0, 2 * np.pi, 32, endpoint=False)
    pts = np.c_[np.cos(angles), np.sin(angles)]
    assert planner._local_angle(np.array([0.0, 0.0]), pts, radius=5.0) == 0.0


def test_local_angle_detects_elongated_strip():
    planner = PegPlanner(SplitConfig(input_path=Path("p.stl")))
    xs = np.linspace(-10, 10, 40)
    pts = np.c_[xs, np.zeros_like(xs)]
    ang = planner._local_angle(np.array([0.0, 0.0]), pts, radius=15.0)
    assert abs(ang) < 1e-6 or abs(abs(ang) - 180.0) < 1e-6


def test_score_candidates_enforces_spacing_and_blocked():
    cfg = SplitConfig(input_path=Path("p.stl"), tolerance=0.15, wall_thickness=1.6)
    planner = PegPlanner(cfg)
    pts = np.array([[0.0, 0.0], [5.0, 0.0], [20.0, 0.0]])
    bdist = np.array([10.0, 10.0, 10.0])
    blocked = np.array([False, False, True])
    placed = [PegSpec(0.0, 0.0, 0.0, width=6.0, depth=6.9)]

    scores = planner._score_candidates(pts, bdist, blocked, width=6.0, placed=placed)
    assert np.all(scores == -1.0)


def test_place_level_continues_past_40_failed_candidates(monkeypatch):
    cfg = SplitConfig(input_path=Path("p.stl"), peg_width=6.0, max_pegs=1)
    planner = PegPlanner(cfg)
    region = Polygon([(0, 0), (100, 0), (100, 100), (0, 100)])
    gx, gy, face_pts, step = planner._build_sample_grid(region)

    calls = {"n": 0}

    def fake_fits(top, bottom, center, angle, inflated, depth):
        calls["n"] += 1
        return calls["n"] > 50

    monkeypatch.setattr(planner, "_fits_in_both_halves", fake_fits)

    placed = []
    planner._place_level(None, None, region, gx, gy, face_pts, step, 6.0, 6.9, 18.0, placed)
    assert len(placed) == 1
    assert calls["n"] == 51
