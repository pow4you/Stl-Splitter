from __future__ import annotations

import manifold3d as mf
import numpy as np
import trimesh
from shapely import affinity
from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry

# Rotations (det +1) that bring the chosen axis to +Z
AXIS_ROTATIONS = {
    "z": np.eye(3),
    "x": np.array([[0, 0, -1], [0, 1, 0], [1, 0, 0]], float),
    "y": np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float),
}
FLIP_X = np.array([[1, 0, 0], [0, -1, 0], [0, 0, -1]], float)  # 180 deg about X


def trimesh_to_manifold(mesh: trimesh.Trimesh) -> mf.Manifold:
    return mf.Manifold(
        mf.Mesh(
            vert_properties=np.asarray(mesh.vertices, dtype=np.float32),
            tri_verts=np.asarray(mesh.faces, dtype=np.uint32),
        )
    )


def manifold_to_trimesh(manifold: mf.Manifold) -> trimesh.Trimesh:
    mesh = manifold.to_mesh()
    return trimesh.Trimesh(
        mesh.vert_properties[:, :3].astype(float),
        mesh.tri_verts,
        process=False,
    )


def make_transform_matrix(rotation: np.ndarray, translation: tuple[float, float, float] = (0, 0, 0)) -> np.ndarray:
    return np.hstack([np.asarray(rotation, float), np.asarray(translation, float).reshape(3, 1)])


def cross_section_to_polygon(cross_section) -> BaseGeometry:
    geom: BaseGeometry | None = None
    polygons = (Polygon(q) for q in cross_section.to_polygons() if len(q) >= 3)
    for poly in sorted(polygons, key=lambda p: -p.area):
        geom = poly if geom is None else geom.symmetric_difference(poly)
    return geom if geom is not None else Polygon()


def mirror_y(geom: BaseGeometry) -> BaseGeometry:
    return affinity.scale(geom, 1, -1, origin=(0, 0))


def create_oriented_box(x: float, y: float, angle: float, width: float, z_lo: float, z_hi: float) -> mf.Manifold:
    box = mf.Manifold.cube([width, width, z_hi - z_lo], center=True)
    return box.translate([0, 0, (z_hi + z_lo) / 2]).rotate([0, 0, angle]).translate([x, y, 0])


def create_square_2d(center: tuple[float, float] | np.ndarray, angle: float, half_size: float) -> Polygon:
    sq = Polygon([
        (-half_size, -half_size),
        (half_size, -half_size),
        (half_size, half_size),
        (-half_size, half_size),
    ])
    return affinity.translate(affinity.rotate(sq, angle, origin=(0, 0)), float(center[0]), float(center[1]))


def build_peg_solid(width: float, depth: float, chamfer: float = 0.5) -> tuple[mf.Manifold, float]:
    """Build a chamfered square peg along Z; leaves 0.25 mm air gap at each socket floor."""
    length = 2 * depth - 0.5
    ch = min(chamfer, width / 4, length / 4)

    def ring(z: float, size: float) -> list[list[float]]:
        h = size / 2
        return [[-h, -h, z], [h, -h, z], [h, h, z], [-h, h, z]]

    pts = (
        ring(0, width - 2 * ch)
        + ring(ch, width)
        + ring(length - ch, width)
        + ring(length, width - 2 * ch)
    )
    return mf.Manifold.hull_points(np.array(pts, float)), length
