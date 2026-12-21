from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .config import SplitConfig
from .mesh_loader import MeshRepairError
from .pipeline import SplitPipeline
from .splitter import CutError


def configure_logging(quiet: bool) -> logging.Logger:
    """Configure the package logger to write to stdout (silenced when quiet=True)."""
    pkg_logger = logging.getLogger("stlsplit")
    pkg_logger.handlers.clear()
    pkg_logger.propagate = False
    if quiet:
        pkg_logger.addHandler(logging.NullHandler())
        pkg_logger.setLevel(logging.CRITICAL + 1)
    else:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(message)s"))
        pkg_logger.addHandler(handler)
        pkg_logger.setLevel(logging.INFO)
    return pkg_logger


def parse_args(argv: list[str] | None = None) -> SplitConfig:
    parser = argparse.ArgumentParser(
        description="Split an STL into flat-lying halves with auto-placed square pegs."
    )
    parser.add_argument("input", type=Path)
    parser.add_argument("-o", "--out", type=Path, help="output folder (default: <name>_split next to input)")
    parser.add_argument("--axis", choices=["auto", "x", "y", "z"], default="auto",
                        help="axis the cut plane is perpendicular to (auto = largest peggable cut face)")
    parser.add_argument("--offset", type=float, default=0.0, help="cut position, mm from bounding-box centre")

    sizing = parser.add_mutually_exclusive_group()
    sizing.add_argument("--scale", type=float, default=1.0, help="scale the model first")
    sizing.add_argument("--fit-mm", type=float, help="scale so the longest side is this many mm")

    parser.add_argument("--peg", type=float, default=6.0, help="largest peg width in mm")
    parser.add_argument("--tol", type=float, default=0.15, help="clearance per side in mm")
    parser.add_argument("--wall", type=float, default=1.6, help="minimum material around every socket in mm")
    parser.add_argument("--depth-ratio", type=float, default=1.15, help="socket depth = ratio * peg width")
    parser.add_argument("--max-pegs", type=int, default=10)
    parser.add_argument("--spacing", type=float, help="minimum centre distance between big pegs")
    parser.add_argument("--no-pegs", action="store_true", help="only split, do not add pegs")
    parser.add_argument("--bed", type=float, default=256.0, help="bed size in mm, used for fit warnings")
    parser.add_argument("-q", "--quiet", action="store_true")

    args = parser.parse_args(argv)
    return SplitConfig(
        input_path=args.input,
        output_dir=args.out,
        axis=args.axis,
        offset=args.offset,
        scale=args.scale,
        fit_mm=args.fit_mm,
        peg_width=args.peg,
        tolerance=args.tol,
        wall_thickness=args.wall,
        depth_ratio=args.depth_ratio,
        max_pegs=args.max_pegs,
        spacing=args.spacing,
        no_pegs=args.no_pegs,
        bed_size=args.bed,
        quiet=args.quiet,
    )


def main(argv: list[str] | None = None) -> None:
    config = parse_args(argv)
    configure_logging(config.quiet)
    try:
        SplitPipeline(config).run()
    except (MeshRepairError, CutError, ValueError, OSError) as exc:
        sys.exit(f"error: {exc}")
