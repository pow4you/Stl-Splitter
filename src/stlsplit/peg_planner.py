from __future__ import annotations

import logging
import math

import manifold3d as mf
import numpy as np
import shapely
from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry

from .config import PegSpec, SplitConfig
from .geometry import create_oriented_box, create_square_2d, cross_section_to_polygon, mirror_y

logger = logging.getLogger(__name__)


class PegPlanner:
    """Plans and boolean-verifies alignment peg positions across both halves."""

    LEVEL_FACTORS = (1.0, 0.83, 0.67, 0.5)
    MIN_PEG_WIDTH = 2.0
    STANDARD_MIN_DEPTH = 3.0
    MIN_SOCKET_DEPTH = 1.5
    MAX_PROBES_PER_ATTEMPT = 200

    def __init__(self, config: SplitConfig):
        self.config = config

    def plan(self, top: mf.Manifold, bottom: mf.Manifold) -> list[PegSpec]:
        if self.config.max_pegs == 0 or self.config.peg_width < self.MIN_PEG_WIDTH:
            return []

        max_half_height = min(float(top.bounding_box()[5]), float(bottom.bounding_box()[5]))
        max_available_depth = max_half_height - self.config.wall_thickness
        if max_available_depth < self.MIN_SOCKET_DEPTH:
            return []

        levels = self._compute_peg_levels(max_available_depth=max_available_depth)
        if not levels:
            return []

        if max_available_depth < self.STANDARD_MIN_DEPTH:
            logger.info(
                "note: capping socket depth to %.2f mm to fit the %.1f mm half with a %.1f mm wall.",
                levels[0][1],
                max_half_height,
                self.config.wall_thickness,
            )

        base_region = self._shared_cross_section(top, bottom, min(0.3, max_half_height - 1e-2))
        if base_region.is_empty:
            return []

        gx, gy, face_pts, step = self._build_sample_grid(base_region)
        spacing_base = self.config.spacing or (3.0 * self.config.peg_width)
        placed: list[PegSpec] = []

        for width, depth in levels:
            if len(placed) >= self.config.max_pegs:
                break
            slice_height = min(depth + self.config.wall_thickness, max_half_height - 1e-2)
            region = self._shared_cross_section(top, bottom, slice_height)
            self._place_level(top, bottom, region, gx, gy, face_pts, step, width, depth, spacing_base, placed)

        return placed

    def _compute_peg_levels(self, max_available_depth: float | None = None) -> list[tuple[float, float]]:
        capped_depth: float | None = None
        if max_available_depth is not None:
            if max_available_depth < self.MIN_SOCKET_DEPTH:
                return []
            capped_depth = math.floor(max_available_depth * 100.0) / 100.0

        levels = []
        for factor in self.LEVEL_FACTORS:
            width = self.config.peg_width * factor
            if width >= self.MIN_PEG_WIDTH:
                depth = max(self.STANDARD_MIN_DEPTH, self.config.depth_ratio * width)
                if capped_depth is not None:
                    depth = min(depth, capped_depth)
                levels.append((round(width, 2), round(depth, 2)))
        return levels

    def _shared_cross_section(self, top: mf.Manifold, bottom: mf.Manifold, height: float) -> BaseGeometry:
        if height <= 0:
            return Polygon()
        top_poly = cross_section_to_polygon(top.slice(height))
        bot_poly = mirror_y(cross_section_to_polygon(bottom.slice(height)))
        return top_poly.intersection(bot_poly)

    def _build_sample_grid(self, region: BaseGeometry) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
        min_x, min_y, max_x, max_y = region.bounds
        step = max(0.4, self.config.peg_width / 10.0)
        gx, gy = np.meshgrid(np.arange(min_x, max_x, step), np.arange(min_y, max_y, step))
        gx, gy = gx.ravel(), gy.ravel()
        in_face = shapely.contains_xy(region, gx, gy)
        return gx, gy, np.c_[gx[in_face], gy[in_face]], step

    def _local_angle(self, center: np.ndarray, face_pts: np.ndarray, radius: float) -> float:
        neighbors = face_pts[np.linalg.norm(face_pts - center, axis=1) < radius]
        if len(neighbors) < 8:
            return 0.0
        _, singular_vals, vt = np.linalg.svd(neighbors - neighbors.mean(0), full_matrices=False)
        if singular_vals[0] / max(singular_vals[1], 1e-9) < 1.35:
            return 0.0
        return math.degrees(math.atan2(vt[0][1], vt[0][0]))

    def _place_level(
        self,
        top: mf.Manifold,
        bottom: mf.Manifold,
        region: BaseGeometry,
        gx: np.ndarray,
        gy: np.ndarray,
        face_pts: np.ndarray,
        step: float,
        width: float,
        depth: float,
        spacing_base: float,
        placed: list[PegSpec],
    ) -> None:
        if region.is_empty:
            return

        reach = width / 2 + self.config.tolerance + self.config.wall_thickness
        inner = region.buffer(-reach)
        if inner.is_empty:
            return

        mask = shapely.contains_xy(inner, gx, gy)
        pts = np.c_[gx[mask], gy[mask]]
        if len(pts) == 0:
            return

        min_spacing = max(spacing_base * width / self.config.peg_width, 2.4 * (width + 2 * self.config.tolerance))
        boundary_dist = shapely.distance(inner.boundary, shapely.points(pts[:, 0], pts[:, 1]))
        blocked = np.zeros(len(pts), dtype=bool)
        inflated = width + 2 * self.config.tolerance + 2 * self.config.wall_thickness
        probe_skip_radius = max(step, 0.25 * width)

        while len(placed) < self.config.max_pegs:
            scores = self._score_candidates(pts, boundary_dist, blocked, width, placed)
            threshold = min_spacing if placed else 0.0
            eligible = np.flatnonzero(scores >= threshold)
            if len(eligible) == 0:
                break
            order = eligible[np.argsort(-scores[eligible])]

            found = False
            probes_done = 0
            failed_probe_centers: list[np.ndarray] = []

            for idx in order:
                center = pts[idx]
                if failed_probe_centers and any(
                    math.hypot(float(center[0] - c[0]), float(center[1] - c[1])) < probe_skip_radius
                    for c in failed_probe_centers
                ):
                    continue

                angle = self._local_angle(center, face_pts, 3 * width + 6)

                if not region.contains(create_square_2d(center, angle, inflated / 2)):
                    blocked[idx] = True
                    continue

                if not self._fits_in_both_halves(top, bottom, center, angle, inflated, depth):
                    blocked[idx] = True
                    failed_probe_centers.append(center)
                    probes_done += 1
                    if probes_done >= self.MAX_PROBES_PER_ATTEMPT:
                        break
                    continue

                placed.append(PegSpec(float(center[0]), float(center[1]), float(angle), width, depth))
                found = True
                break

            if not found:
                break

    def _score_candidates(
        self,
        pts: np.ndarray,
        boundary_dist: np.ndarray,
        blocked: np.ndarray,
        width: float,
        placed: list[PegSpec],
    ) -> np.ndarray:
        valid = ~blocked
        min_dist = boundary_dist.copy() if not placed else np.full(len(pts), np.inf)

        for peg in placed:
            dist = np.hypot(pts[:, 0] - peg.x, pts[:, 1] - peg.y)
            required = (width + peg.width) * 0.71 + 2 * self.config.tolerance + self.config.wall_thickness + 0.5
            valid &= dist >= max(required, 0.0)
            min_dist = np.minimum(min_dist, dist)

        return np.where(valid, min_dist, -1.0)

    def _fits_in_both_halves(
        self,
        top: mf.Manifold,
        bottom: mf.Manifold,
        center: np.ndarray,
        angle: float,
        inflated: float,
        depth: float,
    ) -> bool:
        total_height = depth + self.config.wall_thickness
        expected_vol = inflated * inflated * total_height
        checks = (
            (top, float(center[0]), float(center[1]), angle),
            (bottom, float(center[0]), float(-center[1]), -angle),
        )
        for half, x, y, ang in checks:
            probe = create_oriented_box(x, y, ang, inflated, -1.0, total_height)
            if abs((half ^ probe).volume() - expected_vol) > 3e-3 * expected_vol:
                return False
        return True
