from __future__ import annotations

import logging
from pathlib import Path

import manifold3d as mf
import networkx as nx
import numpy as np
import trimesh

from .geometry import trimesh_to_manifold

logger = logging.getLogger(__name__)


class MeshRepairError(RuntimeError):
    """Raised when an input mesh cannot be repaired into a valid closed solid."""


def _bbox_contains(outer: tuple[float, ...], inner: tuple[float, ...]) -> bool:
    span = max(outer[3] - outer[0], outer[4] - outer[1], outer[5] - outer[2])
    eps = max(1e-3, 1e-4 * span)
    return (
        inner[0] >= outer[0] - eps
        and inner[1] >= outer[1] - eps
        and inner[2] >= outer[2] - eps
        and inner[3] <= outer[3] + eps
        and inner[4] <= outer[4] + eps
        and inner[5] <= outer[5] + eps
    )


def _combine_nested_solids(manifolds: list[mf.Manifold]) -> tuple[mf.Manifold, int]:
    """Combine repaired shells using even-odd containment so hollow cavities stay hollow.

    Deduplicates coincident shells first, then sorts by volume descending and checks
    strict containment: depth 0 is added, depth 1 (cavity) is subtracted, depth 2
    (island inside a cavity) is added, and so on. Touching or partially overlapping
    non-nested shells both sit at depth 0 and are unioned.
    """
    ordered = sorted(manifolds, key=lambda m: float(m.volume()), reverse=True)
    volumes = [float(m.volume()) for m in ordered]
    bboxes = [m.bounding_box() for m in ordered]

    # Remove near-identical duplicate shells so they do not cancel each other out.
    kept_indices: list[int] = []
    for i in range(len(ordered)):
        is_duplicate = False
        for j in kept_indices:
            if abs(volumes[i] - volumes[j]) <= 1e-3 * volumes[j] and _bbox_contains(bboxes[j], bboxes[i]):
                overlap = float((ordered[i] ^ ordered[j]).volume())
                if overlap >= 0.999 * volumes[i]:
                    is_duplicate = True
                    break
        if not is_duplicate:
            kept_indices.append(i)

    solids = [ordered[i] for i in kept_indices]
    vols = [volumes[i] for i in kept_indices]
    bbs = [bboxes[i] for i in kept_indices]

    depths = [0] * len(solids)
    for i in range(len(solids)):
        for j in range(i):
            if vols[j] <= vols[i] * (1.0 + 1e-3):
                continue
            if not _bbox_contains(bbs[j], bbs[i]):
                continue
            overlap = float((solids[i] ^ solids[j]).volume())
            if overlap >= 0.999 * vols[i]:
                depths[i] += 1

    combined = solids[0]
    subtracted_count = 0
    for i in range(1, len(solids)):
        if depths[i] % 2 == 1:
            combined = combined - solids[i]
            subtracted_count += 1
        else:
            combined = combined + solids[i]

    return combined, subtracted_count


class MeshLoader:
    """Loads, scales, and repairs STL meshes into valid manifold solids."""

    def load(self, path: Path, scale: float = 1.0, fit_mm: float | None = None) -> tuple[mf.Manifold, float]:
        mesh = self._load_and_clean(path)
        mesh, applied_scale = self._apply_scaling(mesh, scale, fit_mm)

        logger.info(
            "loaded %d triangles, extents %s mm (scale x%g)",
            len(mesh.faces),
            np.round(mesh.extents, 2).tolist(),
            applied_scale,
        )

        solid = self._try_direct_conversion(mesh)
        if solid is not None:
            return solid, applied_scale

        logger.info("mesh is not a clean closed solid -> repairing (capping open rims, welding shells)")
        return self._repair_into_solid(mesh), applied_scale

    def _load_and_clean(self, path: Path) -> trimesh.Trimesh:
        mesh = trimesh.load(str(path), force="mesh")
        mesh.merge_vertices()
        mesh.update_faces(mesh.nondegenerate_faces())
        mesh.remove_unreferenced_vertices()
        return mesh

    def _apply_scaling(
        self, mesh: trimesh.Trimesh, scale: float, fit_mm: float | None
    ) -> tuple[trimesh.Trimesh, float]:
        if fit_mm is not None:
            max_extent = float(mesh.extents.max())
            if max_extent <= 0:
                raise MeshRepairError("Mesh has zero extent and cannot be scaled with --fit-mm.")
            scale = fit_mm / max_extent
        if scale != 1.0:
            mesh.apply_scale(scale)
        return mesh, scale

    def _try_direct_conversion(self, mesh: trimesh.Trimesh) -> mf.Manifold | None:
        if mesh.is_watertight and mesh.is_winding_consistent and mesh.volume > 0:
            manifold = trimesh_to_manifold(mesh)
            if manifold.status().name == "NoError":
                return manifold
        return None

    def _repair_into_solid(self, mesh: trimesh.Trimesh) -> mf.Manifold:
        parts = [p for p in mesh.split(only_watertight=False) if len(p.faces) >= 4]
        valid_solids = []

        for part in parts:
            repaired = self._repair_shell(part)
            if repaired is not None:
                valid_solids.append(repaired)
            else:
                logger.info("  skipped an unrepairable shell (%d triangles)", len(part.faces))

        if not valid_solids:
            raise MeshRepairError(
                "Could not turn the mesh into a closed solid. Repair it first "
                "(e.g. Blender 'Remesh'/'3D-Print Toolbox', or Meshmixer 'Make Solid')."
            )

        combined = self._combine_shells(valid_solids)
        logger.info("  repaired into %d solid body(ies)", len(combined.decompose()))
        return combined

    def _repair_shell(self, shell: trimesh.Trimesh) -> trimesh.Trimesh | None:
        shell = self._cap_open_loops(shell)
        if not shell.is_watertight:
            trimesh.repair.fill_holes(shell)
        trimesh.repair.fix_normals(shell)
        trimesh.repair.fix_inversion(shell)
        return shell if (shell.is_watertight and shell.volume > 0) else None

    def _combine_shells(self, shells: list[trimesh.Trimesh]) -> mf.Manifold:
        manifolds: list[mf.Manifold] = []
        for shell in shells:
            m_shell = trimesh_to_manifold(shell)
            if m_shell.status().name != "NoError":
                logger.info("  skipped a shell manifold3d rejects")
                continue
            if m_shell.volume() > 0:
                manifolds.append(m_shell)

        if not manifolds:
            raise MeshRepairError("Repaired shells are still not valid manifolds.")

        combined, subtracted_count = _combine_nested_solids(manifolds)
        if subtracted_count:
            logger.info("  preserved %d inner cavity shell(s)", subtracted_count)
        return combined

    @staticmethod
    def _cap_open_loops(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
        """Close planar open boundary loops with a triangle fan; collapse tiny loops."""
        edges = mesh.edges_sorted
        unique_edges, counts = np.unique(edges, axis=0, return_counts=True)
        open_edges = unique_edges[counts == 1]
        if len(open_edges) == 0:
            return mesh

        graph = nx.Graph()
        graph.add_edges_from(open_edges.tolist())
        vertices = mesh.vertices.copy()
        new_vertices: list[np.ndarray] = []
        faces = mesh.faces.tolist()
        directed_edges = {(f[i], f[(i + 1) % 3]) for f in faces for i in range(3)}

        for component in nx.connected_components(graph):
            subgraph = graph.subgraph(component)
            cycles = nx.cycle_basis(subgraph)
            if len(cycles) != 1 or max(d for _, d in subgraph.degree()) != 2:
                continue

            loop = cycles[0]
            pts = vertices[loop]
            centroid = pts.mean(0)
            if np.linalg.norm(pts - centroid, axis=1).max() < 2e-3:
                vertices[loop] = centroid
                continue

            center_idx = len(vertices) + len(new_vertices)
            new_vertices.append(centroid)
            for a, b in zip(loop, loop[1:] + loop[:1]):
                faces.append([b, a, center_idx] if (a, b) in directed_edges else [a, b, center_idx])

        if new_vertices:
            vertices = np.vstack([vertices, np.asarray(new_vertices, dtype=vertices.dtype)])

        capped = trimesh.Trimesh(vertices, faces, process=False)
        capped.merge_vertices(digits_vertex=6)
        capped.update_faces(capped.nondegenerate_faces())
        capped.remove_unreferenced_vertices()
        return capped
