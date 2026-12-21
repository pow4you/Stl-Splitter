from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

import manifold3d as mf

from .config import PegSpec, SplitConfig, SplitResult
from .exporter import StlExporter
from .geometry import create_oriented_box
from .mesh_loader import MeshLoader
from .peg_planner import PegPlanner
from .splitter import FixedAxisStrategy, MaxAreaAxisStrategy, PegAwareAxisStrategy, SolidSplitter

logger = logging.getLogger(__name__)


class SplitPipeline:
    """Orchestrates loading, splitting, peg planning, socket carving, and exporting."""

    def __init__(
        self,
        config: SplitConfig,
        *,
        loader: MeshLoader | None = None,
        splitter: SolidSplitter | None = None,
        peg_planner: PegPlanner | None = None,
        exporter_factory: Callable[[SplitConfig, Path], StlExporter] = StlExporter,
    ):
        self.config = config
        self.loader = loader if loader is not None else MeshLoader()
        if splitter is not None:
            self.splitter = splitter
        else:
            no_pegs_possible = (
                config.no_pegs
                or config.max_pegs == 0
                or config.peg_width < PegPlanner.MIN_PEG_WIDTH
            )
            if config.axis != "auto":
                strategy = FixedAxisStrategy(config.axis)
            elif no_pegs_possible:
                strategy = MaxAreaAxisStrategy()
            else:
                strategy = PegAwareAxisStrategy(
                    peg_width=config.peg_width,
                    tolerance=config.tolerance,
                    wall_thickness=config.wall_thickness,
                    depth_ratio=config.depth_ratio,
                )
            self.splitter = SolidSplitter(strategy)
        self.peg_planner = peg_planner if peg_planner is not None else PegPlanner(config)
        self.exporter_factory = exporter_factory

    def run(self) -> SplitResult:
        base_name = self.config.input_path.stem
        out_dir = self.config.output_dir or (self.config.input_path.resolve().parent / f"{base_name}_split")

        solid, scale = self.loader.load(self.config.input_path, self.config.scale, self.config.fit_mm)
        cut = self.splitter.split(solid, self.config.offset)
        logger.info("cut plane perpendicular to %s, face area %.0f mm^2", cut.axis, cut.cut_face_area)

        skip_pegs = self.config.no_pegs or self.config.max_pegs == 0
        pegs = [] if skip_pegs else self.peg_planner.plan(cut.top_half, cut.bottom_half)
        self._log_peg_warnings(pegs, cut.top_half, cut.bottom_half)

        top_socketed, bottom_socketed = self._carve_sockets(cut.top_half, cut.bottom_half, pegs)
        result = SplitResult(
            input_name=base_name,
            scale=scale,
            axis=cut.axis,
            cut_face_area=cut.cut_face_area,
            top_half=top_socketed,
            bottom_half=bottom_socketed,
            pegs=pegs,
        )
        self.exporter_factory(self.config, Path(out_dir)).export(result)
        return result

    def _carve_sockets(
        self, top: mf.Manifold, bottom: mf.Manifold, pegs: list[PegSpec]
    ) -> tuple[mf.Manifold, mf.Manifold]:
        for peg in pegs:
            socket_width = peg.width + 2 * self.config.tolerance
            top = top - create_oriented_box(peg.x, peg.y, peg.angle_deg, socket_width, -1.0, peg.depth)
            bottom = bottom - create_oriented_box(peg.x, -peg.y, -peg.angle_deg, socket_width, -1.0, peg.depth)
        return top, bottom

    def _log_peg_warnings(self, pegs: list[PegSpec], top: mf.Manifold, bottom: mf.Manifold) -> None:
        if self.config.no_pegs or self.config.max_pegs == 0:
            return
        if self.config.peg_width < PegPlanner.MIN_PEG_WIDTH:
            logger.info(
                "note: --peg %g mm is below minimum %.1f mm; no pegs placed.",
                self.config.peg_width,
                PegPlanner.MIN_PEG_WIDTH,
            )
            return
        if not pegs:
            min_half_height = min(float(top.bounding_box()[5]), float(bottom.bounding_box()[5]))
            min_needed = PegPlanner.MIN_SOCKET_DEPTH + self.config.wall_thickness
            if min_half_height < min_needed:
                logger.warning(
                    "WARNING: halves are too thin for any socket (thinner half is %.2f mm, "
                    "need at least %.2f mm = %.1f mm min socket + %.1f mm wall). "
                    "Try a smaller --wall, an orientation with thicker halves, or --no-pegs.",
                    min_half_height,
                    min_needed,
                    PegPlanner.MIN_SOCKET_DEPTH,
                    self.config.wall_thickness,
                )
            else:
                logger.warning(
                    "WARNING: no peg fits anywhere (walls too thin?). "
                    "Try --wall 0.8, a smaller --peg, or a bigger model."
                )
        elif 0 < len(pegs) < 3:
            logger.info("note: only %d peg(s) fit - add glue along the whole seam for alignment.", len(pegs))
