from __future__ import annotations

import json
import logging
from pathlib import Path

import manifold3d as mf
import numpy as np

from .config import PegSpec, SplitConfig, SplitResult
from .geometry import build_peg_solid, manifold_to_trimesh

logger = logging.getLogger(__name__)


class StlExporter:
    """Exports socketed split halves, packed alignment pegs, and a JSON report."""

    def __init__(self, config: SplitConfig, output_dir: Path):
        self.config = config
        self.output_dir = output_dir

    def export(self, result: SplitResult) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)

        halves_meta = {}
        for label, manifold in (("half1", result.top_half), ("half2", result.bottom_half)):
            halves_meta[label] = self._export_half(result.input_name, label, manifold)

        if result.pegs:
            self._export_pegs(result.input_name, result.pegs)

        self._export_report(result, halves_meta)
        logger.info("done -> %s", self.output_dir)

    def _export_half(self, base_name: str, label: str, manifold: mf.Manifold) -> dict[str, object]:
        mesh = manifold_to_trimesh(manifold)
        bounds = mesh.bounds
        mesh.apply_translation([
            -(bounds[0][0] + bounds[1][0]) / 2,
            -(bounds[0][1] + bounds[1][1]) / 2,
            -bounds[0][2],
        ])
        mesh.export(str(self.output_dir / f"{base_name}_{label}.stl"))

        extents = np.round(mesh.extents, 1).tolist()
        watertight = bool(mesh.is_watertight)
        logger.info("%s: %s mm, watertight=%s", label, extents, watertight)

        if max(mesh.extents[0], mesh.extents[1]) > self.config.bed_size:
            logger.warning(
                "  WARNING: %s is larger than a %g mm bed, rotate it diagonally or scale down.",
                label,
                self.config.bed_size,
            )
        return {"extents_mm": extents, "watertight": watertight}

    def _export_pegs(self, base_name: str, pegs: list[PegSpec], max_row_width: float | None = None) -> None:
        row_limit = (
            max_row_width
            if max_row_width is not None
            else max(self.config.bed_size - 20.0, self.config.bed_size * 0.8)
        )
        packed = None
        x_cursor, y_cursor, row_height = 0.0, 0.0, 0.0

        for peg in pegs:
            solid, length = build_peg_solid(peg.width, peg.depth)
            solid = solid.rotate([0, 90, 0])
            bbox = solid.bounding_box()

            if x_cursor > 0.0 and x_cursor + length > row_limit:
                x_cursor = 0.0
                y_cursor += row_height + 4.0
                row_height = 0.0

            solid = solid.translate([x_cursor - bbox[0], y_cursor - bbox[1], -bbox[2]])
            x_cursor += length + 4.0
            row_height = max(row_height, peg.width)
            packed = solid if packed is None else packed + solid

        if packed is None:
            return
        mesh = manifold_to_trimesh(packed)
        mesh.export(str(self.output_dir / f"{base_name}_pegs.stl"))
        extents = mesh.extents.round(1).tolist()
        logger.info("pegs: %d -> %s_pegs.stl (%s mm)", len(pegs), base_name, extents)

        if max(mesh.extents[0], mesh.extents[1]) > self.config.bed_size:
            logger.warning(
                "  WARNING: pegs sheet (%s mm) is larger than a %g mm bed; "
                "reduce --max-pegs or split into separate print jobs.",
                extents,
                self.config.bed_size,
            )

    def _export_report(self, result: SplitResult, halves_meta: dict[str, dict[str, object]]) -> None:
        report = {
            "input": self.config.input_path.name,
            "scale": result.scale,
            "axis": result.axis,
            "cut_face_mm2": round(result.cut_face_area, 1),
            "tol_per_side_mm": self.config.tolerance,
            "wall_mm": self.config.wall_thickness,
            "coordinate_frame": (
                "half1 cut-face frame (axis rotated to +Z, cut plane at z=0, "
                "before independent bed re-centering; half2 mirrors y -> -y and angle -> -angle)"
            ),
            "pegs": [peg.to_report_dict(self.config.tolerance) for peg in result.pegs],
            "halves": halves_meta,
        }
        report_path = self.output_dir / f"{result.input_name}_report.json"
        with report_path.open("w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2)
