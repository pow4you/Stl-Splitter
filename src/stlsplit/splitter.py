from __future__ import annotations

from abc import ABC, abstractmethod

import manifold3d as mf

from .config import CutResult
from .geometry import AXIS_ROTATIONS, FLIP_X, cross_section_to_polygon, make_transform_matrix


class CutError(RuntimeError):
    """Raised when the cut plane misses the model."""


class AxisStrategy(ABC):
    """Strategy interface for determining the optimal splitting axis."""

    @abstractmethod
    def select(self, solid: mf.Manifold, offset: float) -> tuple[str, float, mf.Manifold, float]:
        """Return (axis_name, cut_area, rotated_solid, z_cut)."""


class FixedAxisStrategy(AxisStrategy):
    def __init__(self, axis: str):
        if axis not in AXIS_ROTATIONS:
            raise ValueError(f"axis must be one of {tuple(AXIS_ROTATIONS)}, got {axis!r}")
        self.axis = axis

    def select(self, solid: mf.Manifold, offset: float) -> tuple[str, float, mf.Manifold, float]:
        rotated = solid.transform(make_transform_matrix(AXIS_ROTATIONS[self.axis]))
        bbox = rotated.bounding_box()
        z_cut = (bbox[2] + bbox[5]) / 2 + offset
        area = cross_section_to_polygon(rotated.slice(z_cut)).area
        return self.axis, area, rotated, z_cut


class MaxAreaAxisStrategy(AxisStrategy):
    def select(self, solid: mf.Manifold, offset: float) -> tuple[str, float, mf.Manifold, float]:
        candidates = (FixedAxisStrategy(ax).select(solid, offset) for ax in ("x", "y", "z"))
        return max(candidates, key=lambda res: res[1])


class PegAwareAxisStrategy(AxisStrategy):
    """Select the axis maximizing cut-face area where full-size pegs fit in both halves.

    Falls back to largest raw cut-face area if no axis has enough thickness/width for a
    full-size peg (ties break x -> y -> z).
    """

    def __init__(
        self,
        peg_width: float = 6.0,
        tolerance: float = 0.15,
        wall_thickness: float = 1.6,
        depth_ratio: float = 1.15,
        min_standard_depth: float = 3.0,
    ):
        self.peg_width = peg_width
        self.tolerance = tolerance
        self.wall_thickness = wall_thickness
        self.depth_ratio = depth_ratio
        self.min_standard_depth = min_standard_depth

    def _peggable_area(self, rotated: mf.Manifold, z_cut: float, raw_area: float) -> float:
        if raw_area <= 0:
            return 0.0
        bbox = rotated.bounding_box()
        depth = max(self.min_standard_depth, self.depth_ratio * self.peg_width)
        height = depth + self.wall_thickness
        if z_cut + height >= bbox[5] or z_cut - height <= bbox[2]:
            return 0.0
        # Because bottom is flipped 180 deg about X and then mirrored in Y, slicing rotated
        # directly at z_cut - height aligns with z_cut + height in the same XY frame.
        upper = cross_section_to_polygon(rotated.slice(z_cut + height))
        lower = cross_section_to_polygon(rotated.slice(z_cut - height))
        shared = upper.intersection(lower)
        if shared.is_empty:
            return 0.0
        reach = self.peg_width / 2 + self.tolerance + self.wall_thickness
        inner = shared.buffer(-reach)
        return 0.0 if inner.is_empty else float(inner.area)

    def select(self, solid: mf.Manifold, offset: float) -> tuple[str, float, mf.Manifold, float]:
        best_result: tuple[str, float, mf.Manifold, float] | None = None
        best_score: tuple[float, float] = (-1.0, -1.0)
        for ax in ("x", "y", "z"):
            res = FixedAxisStrategy(ax).select(solid, offset)
            _, area, rotated, z_cut = res
            score = (self._peggable_area(rotated, z_cut, area), area)
            if score > best_score:
                best_score = score
                best_result = res
        assert best_result is not None
        return best_result


class SolidSplitter:
    """Cuts a manifold solid into two flat-lying halves along a chosen axis."""

    def __init__(self, strategy: AxisStrategy):
        self.strategy = strategy

    def split(self, solid: mf.Manifold, offset: float) -> CutResult:
        axis, area, rotated, z_cut = self.strategy.select(solid, offset)
        if area <= 0:
            raise CutError("The cut plane does not hit the model (check --offset).")

        bbox = rotated.bounding_box()
        cx = (bbox[0] + bbox[3]) / 2
        cy = (bbox[1] + bbox[4]) / 2
        big = 10 * float(max(bbox[3] - bbox[0], bbox[4] - bbox[1], bbox[5] - bbox[2])) + 100

        upper_box = mf.Manifold.cube([big, big, big], center=False).translate([cx - big / 2, cy - big / 2, z_cut])
        lower_box = mf.Manifold.cube([big, big, big], center=False).translate([cx - big / 2, cy - big / 2, z_cut - big])

        top = (rotated ^ upper_box).translate([0, 0, -z_cut])
        bottom = (rotated ^ lower_box).translate([0, 0, -z_cut]).transform(make_transform_matrix(FLIP_X))

        if top.is_empty() or bottom.is_empty():
            raise CutError("One half is empty - the cut plane misses the model.")

        return CutResult(axis=axis, cut_face_area=area, top_half=top, bottom_half=bottom)
