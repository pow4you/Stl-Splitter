"""End-to-end tests; skipped automatically when trimesh or manifold3d are missing."""
import json
import numpy as np
import pytest

trimesh = pytest.importorskip("trimesh")
pytest.importorskip("manifold3d")

from stlsplit.config import SplitConfig
from stlsplit.geometry import (
    AXIS_ROTATIONS,
    FLIP_X,
    create_oriented_box,
    make_transform_matrix,
    trimesh_to_manifold,
)
from stlsplit.pipeline import SplitPipeline


def _assert_sockets_align_when_unflipped(original_volume, result, tolerance):
    unflipped_bottom = result.bottom_half.transform(make_transform_matrix(FLIP_X))
    reassembled = result.top_half + unflipped_bottom

    # 1) Every full socket spanning both halves must be empty in the reassembled solid.
    #    This directly catches any mirror bug (e.g., y vs -y or angle vs -angle).
    for peg in result.pegs:
        socket_width = peg.width + 2 * tolerance
        full_socket = create_oriented_box(
            peg.x, peg.y, peg.angle_deg, socket_width, -peg.depth, peg.depth
        )
        assert (reassembled ^ full_socket).volume() < 1e-2

    # 2) Total removed volume must match expected socket volume (no stray/misplaced cuts).
    expected_socket_vol = sum(
        (peg.width + 2 * tolerance) ** 2 * (2 * peg.depth)
        for peg in result.pegs
    )
    actual_removed_vol = original_volume - reassembled.volume()
    assert abs(actual_removed_vol - expected_socket_vol) <= 1e-2 * max(expected_socket_vol, 1.0)


@pytest.mark.parametrize("axis", ["x", "y", "z"])
def test_end_to_end_off_origin_box_and_socket_alignment(tmp_path, axis):
    mesh = trimesh.creation.box(extents=(60.0, 40.0, 30.0))
    mesh.apply_translation([500.0, -300.0, 50.0])
    src = tmp_path / "box.stl"
    mesh.export(str(src))

    out = tmp_path / f"out_{axis}"
    cfg = SplitConfig(input_path=src, output_dir=out, axis=axis, peg_width=6.0)
    result = SplitPipeline(cfg).run()

    orig_vol = trimesh_to_manifold(mesh).transform(make_transform_matrix(AXIS_ROTATIONS[axis])).volume()
    assert result.axis == axis
    assert len(result.pegs) >= 1
    _assert_sockets_align_when_unflipped(orig_vol, result, cfg.tolerance)

    assert (out / "box_half1.stl").exists()
    assert (out / "box_half2.stl").exists()
    assert (out / "box_pegs.stl").exists()
    report = json.loads((out / "box_report.json").read_text(encoding="utf-8"))
    assert report["axis"] == axis
    assert "coordinate_frame" in report
    assert len(report["pegs"]) == len(result.pegs)


def test_end_to_end_thin_model_gets_adaptive_pegs(tmp_path):
    mesh = trimesh.creation.box(extents=(60.0, 40.0, 8.0))  # 4 mm per half
    src = tmp_path / "thin.stl"
    mesh.export(str(src))

    cfg = SplitConfig(input_path=src, output_dir=tmp_path / "out_thin", axis="z", peg_width=6.0)
    result = SplitPipeline(cfg).run()

    assert len(result.pegs) >= 1
    assert all(peg.depth <= 2.4 for peg in result.pegs)
    _assert_sockets_align_when_unflipped(float(mesh.volume), result, cfg.tolerance)


def test_end_to_end_hollow_repaired_mesh_stays_hollow(tmp_path):
    outer = trimesh.creation.box(extents=(60.0, 60.0, 60.0))
    inner = trimesh.creation.box(extents=(40.0, 40.0, 40.0))
    inner.invert()
    # Delete one face from outer to force the repair path.
    outer.update_faces(np.arange(len(outer.faces)) != 0)
    combined = trimesh.util.concatenate([outer, inner])
    src = tmp_path / "hollow.stl"
    combined.export(str(src))

    cfg = SplitConfig(input_path=src, output_dir=tmp_path / "out_hollow", axis="z", peg_width=6.0)
    result = SplitPipeline(cfg).run()

    expected_hollow_vol = 60.0 ** 3 - 40.0 ** 3
    _assert_sockets_align_when_unflipped(expected_hollow_vol, result, cfg.tolerance)


def test_end_to_end_open_shell_repair(tmp_path):
    box = trimesh.creation.box(extents=(40.0, 40.0, 40.0))
    box.update_faces(np.arange(len(box.faces)) != 0)
    src = tmp_path / "open.stl"
    box.export(str(src))

    cfg = SplitConfig(input_path=src, output_dir=tmp_path / "out_open", axis="z", peg_width=6.0)
    result = SplitPipeline(cfg).run()
    assert len(result.pegs) >= 1
    _assert_sockets_align_when_unflipped(40.0 ** 3, result, cfg.tolerance)
