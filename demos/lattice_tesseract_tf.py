#!/usr/bin/env python3
"""Lattice tesseract / hypertorus as multiplex math arrays.

Patent alignment (substrate only — gate lives in lattice_patent_gate.py)
-----------------------------------------------------------------------
  App 19/691,526 · docket SCBE-2026-0001 · title includes TLCFI.
  Filed stack L5 = Hyper-Torus  ↔  topology="hypertorus" here.
  Hypercube mesh is the bounded 4-cube dual substrate for TLCFI routes.
  Claim-bearing primaries (PBHG, TLCFI, fail-to-noise, Lyapunov) are NOT
  renamed here; see lattice_patent_gate.py. Additive-only rule applies.

Topologies
----------
  hypercube   — gridded 4-cube (tesseract lattice). n cells/axis → (n+1)^4 verts.
  hypertorus  — discrete 4-torus T^4 = (Z/nZ)^4. n verts/axis, wrap-around edges.
                (filed stack layer L5 Hyper-Torus)

Both share the same multiplex layout:
  grid          (m,m,m,m,4) coords
  edge layers   4 axis graphs on the same vertices
  cube families 4 fixed-axis unit-cube stacks
  rotations     6 SO(4) plane matrices (xy,xz,xw,yz,yw,zw)

Backend (auto)
--------------
  1. TensorFlow  if importable
  2. PyTorch     if importable   ← you have torch 2.6+cu124
  3. NumPy       fallback
  4. JAX         optional via --backend jax

  (pip list on this machine: torch + jax present, tensorflow absent.)

Usage
-----
  python lattice_tesseract_tf.py --selfcheck
  python lattice_tesseract_tf.py --n 4 --topology hypercube
  python lattice_tesseract_tf.py --n 4 --topology hypertorus --export t4.npz
  python lattice_tesseract_tf.py --n 3 --topology both --json-summary

Pairs with: demos/lattice-tesseract.html
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple

import numpy as np

Topology = Literal["hypercube", "hypertorus"]
TOPOLOGIES: Tuple[Topology, ...] = ("hypercube", "hypertorus")

# ---------------------------------------------------------------------------
# Backend
# ---------------------------------------------------------------------------

_BACKEND = "numpy"
tf = None  # type: ignore
torch = None  # type: ignore
jnp = None  # type: ignore

try:
    import tensorflow as tf  # type: ignore

    _BACKEND = "tensorflow"
except ImportError:
    try:
        import torch as torch  # type: ignore

        _BACKEND = "torch"
    except ImportError:
        pass

# JAX is opt-in (not default) — still importable for --backend jax
try:
    import jax.numpy as jnp  # type: ignore
except ImportError:
    jnp = None  # type: ignore

Array = Any


def set_backend(name: str) -> str:
    """Force backend: tensorflow | torch | numpy | jax."""
    global _BACKEND, tf, torch, jnp
    name = name.lower().strip()
    if name == "tensorflow":
        import tensorflow as _tf  # type: ignore

        tf = _tf
        _BACKEND = "tensorflow"
    elif name == "torch":
        import torch as _torch  # type: ignore

        torch = _torch
        _BACKEND = "torch"
    elif name == "jax":
        import jax.numpy as _jnp  # type: ignore

        jnp = _jnp
        _BACKEND = "jax"
    elif name == "numpy":
        _BACKEND = "numpy"
    else:
        raise ValueError(f"unknown backend: {name}")
    return _BACKEND


def backend_name() -> str:
    return _BACKEND


def as_array(x: Any, dtype: Any = None) -> Array:
    if _BACKEND == "tensorflow":
        return tf.constant(x, dtype=dtype or tf.float64)
    if _BACKEND == "torch":
        t = torch.as_tensor(x)
        if dtype is not None:
            t = t.to(dtype)
        elif t.is_floating_point():
            t = t.to(torch.float64)
        return t
    if _BACKEND == "jax":
        return jnp.asarray(x, dtype=dtype or jnp.float64)
    if dtype is None:
        return np.asarray(x)
    return np.asarray(x, dtype=dtype)


def as_int_array(x: Any) -> Array:
    if _BACKEND == "tensorflow":
        return tf.constant(x, dtype=tf.int32)
    if _BACKEND == "torch":
        return torch.as_tensor(x, dtype=torch.int32)
    if _BACKEND == "jax":
        return jnp.asarray(x, dtype=jnp.int32)
    return np.asarray(x, dtype=np.int32)


def to_numpy(x: Array) -> np.ndarray:
    if _BACKEND == "tensorflow":
        return np.asarray(x.numpy())
    if _BACKEND == "torch":
        return x.detach().cpu().numpy()
    if _BACKEND == "jax":
        return np.asarray(x)
    return np.asarray(x)


def stack(xs: Sequence[Array], axis: int = 0) -> Array:
    if _BACKEND == "tensorflow":
        return tf.stack(list(xs), axis=axis)
    if _BACKEND == "torch":
        return torch.stack(list(xs), dim=axis)
    if _BACKEND == "jax":
        return jnp.stack(list(xs), axis=axis)
    return np.stack(list(xs), axis=axis)


def cos_sin(theta: float) -> Tuple[float, float]:
    return float(np.cos(theta)), float(np.sin(theta))


# ---------------------------------------------------------------------------
# Counts (topology-dependent closed forms)
# ---------------------------------------------------------------------------

PLANES: Tuple[Tuple[int, int], ...] = (
    (0, 1),
    (0, 2),
    (0, 3),
    (1, 2),
    (1, 3),
    (2, 3),
)
PLANE_NAMES: Tuple[str, ...] = ("xy", "xz", "xw", "yz", "yw", "zw")
AXIS_NAMES: Tuple[str, ...] = ("x", "y", "z", "w")


@dataclass(frozen=True)
class LatticeCounts:
    """Closed-form sizes for subdivision n under a topology."""

    n: int
    m: int  # nodes per axis
    topology: Topology

    @property
    def vertices(self) -> int:
        return self.m**4

    @property
    def edges(self) -> int:
        if self.topology == "hypercube":
            # 4 * n * (n+1)^3  forward unit steps, no wrap
            return 4 * self.n * (self.m**3)
        # hypertorus: each of n^4 verts has 4 forward neighbors (wrap)
        return 4 * (self.n**4)

    @property
    def unit_cubes(self) -> int:
        if self.topology == "hypercube":
            # 4 * (n+1) * n^3
            return 4 * self.m * (self.n**3)
        # hypertorus: 4 * n * n^3 = 4 n^4 (every slice wraps)
        return 4 * (self.n**4)

    @property
    def degree(self) -> int:
        """Typical vertex degree (interior for hypercube; all verts for torus)."""
        return 8 if self.topology == "hypertorus" else 4  # hypercube corners lower

    def as_dict(self) -> Dict[str, Any]:
        return {
            "n": self.n,
            "m": self.m,
            "topology": self.topology,
            "vertices": self.vertices,
            "edges": self.edges,
            "unit_cubes": self.unit_cubes,
        }


def counts(n: int, topology: Topology = "hypercube") -> LatticeCounts:
    if n < 1:
        raise ValueError("n must be >= 1")
    if topology == "hypercube":
        return LatticeCounts(n=n, m=n + 1, topology=topology)
    if topology == "hypertorus":
        # n cells = n nodes per axis (periodic identification)
        return LatticeCounts(n=n, m=n, topology=topology)
    raise ValueError(f"unknown topology: {topology}")


def flat_index(i: int, j: int, k: int, l: int, m: int) -> int:
    return i + m * (j + m * (k + m * l))


# ---------------------------------------------------------------------------
# Vertex embeddings
# ---------------------------------------------------------------------------


def vertex_grid_hypercube(n: int) -> np.ndarray:
    """Linear lattice in [-1,1]^4, shape (m,m,m,m,4), m=n+1."""
    m = n + 1
    t = np.linspace(-1.0, 1.0, m)
    ii, jj, kk, ll = np.meshgrid(t, t, t, t, indexing="ij")
    return np.stack([ii, jj, kk, ll], axis=-1)


def vertex_grid_hypertorus(n: int, embed: str = "clifford") -> np.ndarray:
    """Discrete T^4 node positions, shape (n,n,n,n,4).

    embed:
      flat      — angles mapped to [-1,1] (topology-only; looks cubic)
      clifford  — product of two circles in R^4 (Clifford-style T^2×T^2 proxy)
                  θ0,θ1 → one circle pair; θ2,θ3 modulate radii so wrap is visible
    """
    # integer lattice indices
    idx = np.arange(n)
    i, j, k, l = np.meshgrid(idx, idx, idx, idx, indexing="ij")
    if embed == "flat":
        t = (idx.astype(np.float64) / max(n, 1)) * 2.0 - 1.0
        # remap each index through t
        ti = t[i]
        tj = t[j]
        tk = t[k]
        tl = t[l]
        return np.stack([ti, tj, tk, tl], axis=-1)

    # clifford-style embedding in R^4
    th0 = 2.0 * np.pi * i / n
    th1 = 2.0 * np.pi * j / n
    th2 = 2.0 * np.pi * k / n
    th3 = 2.0 * np.pi * l / n
    # two major circles with minor-radius modulation from the other two angles
    r0 = 0.55 + 0.25 * np.cos(th2)
    r1 = 0.55 + 0.25 * np.cos(th3)
    x = r0 * np.cos(th0)
    y = r0 * np.sin(th0)
    z = r1 * np.cos(th1)
    w = r1 * np.sin(th1)
    # slight coupling so th2/th3 also shear the other pair (keeps 4D motion alive)
    x = x + 0.12 * np.cos(th2 + th0)
    z = z + 0.12 * np.sin(th3 + th1)
    return np.stack([x, y, z, w], axis=-1).astype(np.float64)


def vertex_grid(n: int, topology: Topology = "hypercube", embed: str = "clifford") -> Array:
    if topology == "hypercube":
        g = vertex_grid_hypercube(n)
    else:
        g = vertex_grid_hypertorus(n, embed=embed)
    return as_array(g)


def flatten_vertices(grid: Array) -> Array:
    g = to_numpy(grid)
    return as_array(g.reshape(-1, 4))


# ---------------------------------------------------------------------------
# Edge multiplex
# ---------------------------------------------------------------------------


def edge_multiplex(n: int, topology: Topology = "hypercube") -> Dict[str, Any]:
    """One edge layer per 4D axis. Hypertorus wraps with mod m."""
    c = counts(n, topology)
    m, V = c.m, c.vertices
    layers: List[List[Tuple[int, int]]] = [[] for _ in range(4)]
    wrap = topology == "hypertorus"

    for l in range(m):
        for k in range(m):
            for j in range(m):
                for i in range(m):
                    a = flat_index(i, j, k, l, m)
                    if wrap:
                        layers[0].append((a, flat_index((i + 1) % m, j, k, l, m)))
                        layers[1].append((a, flat_index(i, (j + 1) % m, k, l, m)))
                        layers[2].append((a, flat_index(i, j, (k + 1) % m, l, m)))
                        layers[3].append((a, flat_index(i, j, k, (l + 1) % m, m)))
                    else:
                        if i + 1 < m:
                            layers[0].append((a, flat_index(i + 1, j, k, l, m)))
                        if j + 1 < m:
                            layers[1].append((a, flat_index(i, j + 1, k, l, m)))
                        if k + 1 < m:
                            layers[2].append((a, flat_index(i, j, k + 1, l, m)))
                        if l + 1 < m:
                            layers[3].append((a, flat_index(i, j, k, l + 1, m)))

    edges_by_axis = {
        AXIS_NAMES[ax]: as_int_array(
            layers[ax] if layers[ax] else np.zeros((0, 2), dtype=np.int32)
        )
        for ax in range(4)
    }
    counts_list = [len(layers[ax]) for ax in range(4)]
    e_max = max(counts_list) if counts_list else 0
    stacked = np.full((4, e_max, 2), -1, dtype=np.int32)
    for ax in range(4):
        if layers[ax]:
            stacked[ax, : len(layers[ax]), :] = np.asarray(layers[ax], dtype=np.int32)

    out: Dict[str, Any] = {
        "edges_by_axis": edges_by_axis,
        "edges_stacked": as_int_array(stacked),
        "edge_counts": as_int_array(counts_list),
        "wrap": wrap,
    }

    if V <= 625:
        A = np.zeros((4, V, V), dtype=np.float64)
        for ax in range(4):
            for u, v in layers[ax]:
                A[ax, u, v] = 1.0
                A[ax, v, u] = 1.0
        out["adjacency_multiplex"] = as_array(A)

    return out


# ---------------------------------------------------------------------------
# Cube multiplex
# ---------------------------------------------------------------------------


def cube_multiplex(n: int, topology: Topology = "hypercube") -> Dict[str, Any]:
    """Unit 3-cubes. Hypertorus: corners wrap with mod m."""
    c = counts(n, topology)
    m = c.m
    wrap = topology == "hypertorus"
    free_triples = [
        (0, 1, 2),
        (0, 1, 3),
        (0, 2, 3),
        (1, 2, 3),
    ]
    by_fixed: Dict[str, List[List[int]]] = {name: [] for name in AXIS_NAMES}

    # hypercube: fixed f in 0..m-1 (=0..n), free cells 0..n-1 no wrap
    # hypertorus: fixed f in 0..n-1, free cells 0..n-1 with wrap on corners
    f_range = m  # both: 0..m-1  (m=n+1 cube, m=n torus)
    cell_range = n

    for free in free_triples:
        fixed = ({0, 1, 2, 3} - set(free)).pop()
        fname = AXIS_NAMES[fixed]
        for f in range(f_range):
            for c0 in range(cell_range):
                for c1 in range(cell_range):
                    for c2 in range(cell_range):
                        base = [0, 0, 0, 0]
                        base[fixed] = f
                        base[free[0]] = c0
                        base[free[1]] = c1
                        base[free[2]] = c2
                        corners: List[int] = []
                        for mask in range(8):
                            p = base[:]
                            p[free[0]] += 1 if (mask & 1) else 0
                            p[free[1]] += 1 if (mask & 2) else 0
                            p[free[2]] += 1 if (mask & 4) else 0
                            if wrap:
                                p = [q % m for q in p]
                            corners.append(flat_index(p[0], p[1], p[2], p[3], m))
                        by_fixed[fname].append(corners)

    cubes_by_fixed = {
        ax: as_int_array(by_fixed[ax] if by_fixed[ax] else np.zeros((0, 8), dtype=np.int32))
        for ax in AXIS_NAMES
    }
    parts = [to_numpy(cubes_by_fixed[ax]) for ax in AXIS_NAMES if len(to_numpy(cubes_by_fixed[ax]))]
    all_cubes = np.concatenate(parts, axis=0) if parts else np.zeros((0, 8), dtype=np.int32)
    return {
        "cubes_by_fixed": cubes_by_fixed,
        "cubes_all": as_int_array(all_cubes),
        "cube_counts_by_fixed": as_int_array([len(by_fixed[ax]) for ax in AXIS_NAMES]),
        "wrap": wrap,
    }


# ---------------------------------------------------------------------------
# Rotations + projection
# ---------------------------------------------------------------------------


def plane_rotation_matrix(i: int, j: int, theta: float) -> Array:
    c, s = cos_sin(theta)
    R = np.eye(4, dtype=np.float64)
    R[i, i] = c
    R[i, j] = -s
    R[j, i] = s
    R[j, j] = c
    return as_array(R)


def rotation_multiplex(angles: Optional[Sequence[float]] = None) -> Array:
    if angles is None:
        angles = [0.0] * 6
    if len(angles) != 6:
        raise ValueError("angles must have length 6")
    mats = [plane_rotation_matrix(i, j, float(a)) for (i, j), a in zip(PLANES, angles)]
    return stack(mats, axis=0)


def compose_so4(angles: Sequence[float]) -> Array:
    R = np.eye(4, dtype=np.float64)
    for (i, j), a in zip(PLANES, angles):
        R = to_numpy(plane_rotation_matrix(i, j, float(a))) @ R
    return as_array(R)


def rotate_vertices(verts: Array, R: Array) -> Array:
    v = to_numpy(verts)
    r = to_numpy(R)
    return as_array(v @ r.T)


def project_4d_to_3d(verts: Array, perspective: float = 2.8) -> Array:
    v = to_numpy(verts)
    w = v[..., 3]
    # soft clamp so clifford torus w near ±1 does not explode
    denom = perspective - w
    denom = np.where(np.abs(denom) < 1e-4, np.sign(denom) * 1e-4 + 1e-4, denom)
    s = perspective / denom
    return as_array(v[..., :3] * s[..., None])


def project_3d_to_2d(
    pts3: Array,
    *,
    rot_y: float = 0.4,
    rot_x: float = 0.25,
    distance: float = 3.2,
    zoom: float = 1.0,
) -> Array:
    p = to_numpy(pts3)
    cy, sy = cos_sin(rot_y)
    cx, sx = cos_sin(rot_x)
    x, y, z = p[..., 0], p[..., 1], p[..., 2]
    x1 = x * cy - z * sy
    z1 = x * sy + z * cy
    y1 = y * cx - z1 * sx
    z2 = y * sx + z1 * cx
    denom = distance - z2
    denom = np.where(np.abs(denom) < 1e-4, np.sign(denom) * 1e-4 + 1e-4, denom)
    s = (distance / denom) * 180.0 * zoom
    return as_array(np.stack([x1 * s, -y1 * s], axis=-1))


# ---------------------------------------------------------------------------
# Bundle
# ---------------------------------------------------------------------------


@dataclass
class LatticeMultiplex:
    """Configurable n-grid hypercube or hypertorus as multiplex math arrays."""

    n: int
    topology: Topology
    grid: Array
    verts: Array
    edges: Dict[str, Any]
    cubes: Dict[str, Any]
    meta: LatticeCounts
    embed: str = "clifford"

    def rotate(self, angles: Sequence[float]) -> Array:
        return rotate_vertices(self.verts, compose_so4(angles))

    def project(
        self,
        angles: Optional[Sequence[float]] = None,
        *,
        perspective: float = 2.8,
        rot_y: float = 0.4,
        rot_x: float = 0.25,
        zoom: float = 1.0,
    ) -> Array:
        if angles is None:
            angles = [0.3, 0.2, 0.15, 0.1, 0.25, 0.05]
        v4 = self.rotate(angles)
        v3 = project_4d_to_3d(v4, perspective=perspective)
        return project_3d_to_2d(v3, rot_y=rot_y, rot_x=rot_x, zoom=zoom)

    def summary(self) -> Dict[str, Any]:
        edge_total = int(to_numpy(self.edges["edge_counts"]).sum())
        cube_total = int(to_numpy(self.cubes["cubes_all"]).shape[0])
        return {
            "backend": backend_name(),
            "topology": self.topology,
            "embed": self.embed,
            "n": self.n,
            "grid_shape": list(to_numpy(self.grid).shape),
            "verts_shape": list(to_numpy(self.verts).shape),
            "edge_total": edge_total,
            "cube_total": cube_total,
            "wrap": bool(self.edges.get("wrap", False)),
            "expected": self.meta.as_dict(),
            "planes": list(PLANE_NAMES),
            "axes": list(AXIS_NAMES),
            "has_adjacency_multiplex": "adjacency_multiplex" in self.edges,
        }

    def export_npz(self, path: str) -> None:
        payload: Dict[str, np.ndarray] = {
            "n": np.array([self.n], dtype=np.int32),
            "topology": np.array([self.topology]),
            "embed": np.array([self.embed]),
            "grid": to_numpy(self.grid),
            "verts": to_numpy(self.verts),
            "edges_stacked": to_numpy(self.edges["edges_stacked"]),
            "edge_counts": to_numpy(self.edges["edge_counts"]),
            "cubes_all": to_numpy(self.cubes["cubes_all"]),
            "cube_counts_by_fixed": to_numpy(self.cubes["cube_counts_by_fixed"]),
        }
        if "adjacency_multiplex" in self.edges:
            payload["adjacency_multiplex"] = to_numpy(self.edges["adjacency_multiplex"])
        np.savez_compressed(path, **payload)


# Back-compat alias
LatticeTesseractMultiplex = LatticeMultiplex


def build_lattice(
    n: int = 4,
    topology: Topology = "hypercube",
    embed: str = "clifford",
) -> LatticeMultiplex:
    """Build multiplex lattice for hypercube or hypertorus."""
    if topology not in TOPOLOGIES:
        raise ValueError(f"topology must be one of {TOPOLOGIES}")
    meta = counts(n, topology)
    # hypercube ignores embed (always linear); hypertorus uses it
    grid = vertex_grid(n, topology, embed=embed if topology == "hypertorus" else "flat")
    verts = flatten_vertices(grid)
    edges = edge_multiplex(n, topology)
    cubes = cube_multiplex(n, topology)
    return LatticeMultiplex(
        n=n,
        topology=topology,
        grid=grid,
        verts=verts,
        edges=edges,
        cubes=cubes,
        meta=meta,
        embed=embed if topology == "hypertorus" else "linear",
    )


def build_lattice_tesseract(n: int = 4) -> LatticeMultiplex:
    """Back-compat: hypercube lattice."""
    return build_lattice(n, topology="hypercube")


def build_both(
    n: int = 4,
    embed: str = "clifford",
) -> Dict[str, LatticeMultiplex]:
    """Build hypercube and hypertorus side by side (same n)."""
    return {
        "hypercube": build_lattice(n, "hypercube"),
        "hypertorus": build_lattice(n, "hypertorus", embed=embed),
    }


# ---------------------------------------------------------------------------
# Self-check
# ---------------------------------------------------------------------------


def selfcheck(
    n_values: Sequence[int] = (1, 2, 4),
    topologies: Sequence[Topology] = TOPOLOGIES,
) -> bool:
    ok = True
    print(f"backend = {backend_name()}")

    for topology in topologies:
        print(f"\n=== topology: {topology} ===")
        for n in n_values:
            if topology == "hypertorus" and n < 2:
                # T^4 with n=1 is a single point + 4 self-loops conceptually; skip
                print(f"\nn={n}  (skip hypertorus n=1)")
                continue
            L = build_lattice(n, topology)
            exp = counts(n, topology)
            got_v = int(to_numpy(L.verts).shape[0])
            got_e = int(to_numpy(L.edges["edge_counts"]).sum())
            got_c = int(to_numpy(L.cubes["cubes_all"]).shape[0])
            checks = [
                ("vertices", got_v, exp.vertices),
                ("edges", got_e, exp.edges),
                ("unit_cubes", got_c, exp.unit_cubes),
                (
                    "grid_shape",
                    tuple(to_numpy(L.grid).shape),
                    (exp.m, exp.m, exp.m, exp.m, 4),
                ),
            ]
            print(f"\nn={n}")
            for name, got, want in checks:
                passed = got == want
                ok = ok and passed
                print(f"  [{'OK' if passed else 'FAIL'}] {name}: got={got} want={want}")

            if topology == "hypercube" and n == 1:
                classic = got_v == 16 and got_e == 32 and got_c == 8
                ok = ok and classic
                print(f"  [{'OK' if classic else 'FAIL'}] classic tesseract 16/32/8")

            if topology == "hypertorus":
                # regular degree 8: 2*edges/V == 8
                deg = (2 * got_e) / got_v if got_v else 0
                deg_ok = abs(deg - 8.0) < 1e-9
                ok = ok and deg_ok
                print(f"  [{'OK' if deg_ok else 'FAIL'}] 4-regular×2 degree = {deg} (want 8)")

            pts2 = L.project()
            shape_ok = tuple(to_numpy(pts2).shape) == (got_v, 2)
            ok = ok and shape_ok
            print(f"  [{'OK' if shape_ok else 'FAIL'}] project → {tuple(to_numpy(pts2).shape)}")

            if "adjacency_multiplex" in L.edges:
                A = to_numpy(L.edges["adjacency_multiplex"])
                sym = np.allclose(A, np.transpose(A, (0, 2, 1)))
                ok = ok and sym
                print(f"  [{'OK' if sym else 'FAIL'}] adjacency multiplex symmetric {A.shape}")

    # dual build
    both = build_both(3)
    dual_ok = (
        both["hypercube"].topology == "hypercube"
        and both["hypertorus"].topology == "hypertorus"
        and both["hypercube"].meta.vertices == 4**4  # m=4
        and both["hypertorus"].meta.vertices == 3**4
    )
    ok = ok and dual_ok
    print(f"\n[{'OK' if dual_ok else 'FAIL'}] build_both(3): cube V=256 torus V=81")

    Rm = rotation_multiplex([0.1] * 6)
    r_ok = tuple(to_numpy(Rm).shape) == (6, 4, 4)
    ok = ok and r_ok
    print(f"[{'OK' if r_ok else 'FAIL'}] rotation multiplex (6,4,4)")

    print("\n" + ("SELFCHECK PASSED" if ok else "SELFCHECK FAILED"))
    return ok


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = argparse.ArgumentParser(
        description="Lattice hypercube / hypertorus multiplex math arrays"
    )
    p.add_argument("--n", type=int, default=4, help="lattice subdivision")
    p.add_argument(
        "--topology",
        choices=["hypercube", "hypertorus", "both"],
        default="hypercube",
        help="topology (or both)",
    )
    p.add_argument(
        "--embed",
        choices=["clifford", "flat"],
        default="clifford",
        help="hypertorus vertex embedding",
    )
    p.add_argument(
        "--backend",
        choices=["auto", "tensorflow", "torch", "numpy", "jax"],
        default="auto",
        help="force array backend",
    )
    p.add_argument("--selfcheck", action="store_true")
    p.add_argument("--export", type=str, default="", help="write .npz path")
    p.add_argument("--json-summary", action="store_true")
    p.add_argument("--angles", type=str, default="")
    args = p.parse_args(argv)

    if args.backend != "auto":
        set_backend(args.backend)
        print(f"backend forced: {backend_name()}")

    if args.selfcheck:
        return 0 if selfcheck() else 1

    if args.topology == "both":
        pair = build_both(args.n, embed=args.embed)
        summaries = {k: v.summary() for k, v in pair.items()}
        if args.json_summary:
            print(json.dumps(summaries, indent=2))
        else:
            for k, s in summaries.items():
                print(f"\n-- {k} --")
                print(f"  backend  : {s['backend']}")
                print(f"  n        : {s['n']}")
                print(f"  grid     : {s['grid_shape']}")
                print(f"  verts    : {s['verts_shape']}")
                print(f"  edges    : {s['edge_total']} (expect {s['expected']['edges']})")
                print(f"  cubes    : {s['cube_total']} (expect {s['expected']['unit_cubes']})")
                print(f"  wrap     : {s['wrap']}")
        if args.export:
            base = args.export
            if base.endswith(".npz"):
                base = base[:-4]
            for k, L in pair.items():
                path = f"{base}_{k}.npz"
                L.export_npz(path)
                print(f"exported  : {path}")
        return 0

    L = build_lattice(args.n, topology=args.topology, embed=args.embed)  # type: ignore[arg-type]
    summary = L.summary()
    if args.json_summary:
        print(json.dumps(summary, indent=2))
    else:
        print(f"backend     : {summary['backend']}")
        print(f"topology    : {summary['topology']}")
        print(f"embed       : {summary['embed']}")
        print(f"n           : {summary['n']}")
        print(f"grid shape  : {summary['grid_shape']}")
        print(f"verts shape : {summary['verts_shape']}")
        print(f"edges       : {summary['edge_total']}  (expected {summary['expected']['edges']})")
        print(f"unit cubes  : {summary['cube_total']}  (expected {summary['expected']['unit_cubes']})")
        print(f"wrap        : {summary['wrap']}")
        if summary["has_adjacency_multiplex"]:
            print("adjacency   : multiplex A (4, V, V)")
        print("rotation    : 6-plane multiplex (xy,xz,xw,yz,yw,zw)")

    if args.angles:
        ang = [float(x) for x in args.angles.split(",")]
        arr = to_numpy(L.project(ang))
        print(f"projected   : shape {arr.shape}  x=[{arr[:,0].min():.2f},{arr[:,0].max():.2f}]")

    if args.export:
        L.export_npz(args.export)
        print(f"exported    : {args.export}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
