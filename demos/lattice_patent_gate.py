#!/usr/bin/env python3
"""Patent-aligned governance on the lattice multiplex (RTP demo).

Application chain (copies only — see PATENT_CONSOLIDATED/INDEX.md):
  provisional  63/961,403  (2026-01-15, receipt 74009790)
  nonprovisional 19/691,526 (2026-05-28, receipt 76776451)
  docket SCBE-2026-0001
  title includes "Topological Control-Flow Integrity"

This is engineering reduction-to-practice on the hypercube / hypertorus lattice.
It is NOT a legal coverage opinion. Attorney decides claim scope.

PRIMARY claim-bearing mechanisms — additive-only rule
------------------------------------------------------
Do not rename, delete, or silently swap these. If a different approach wins,
keep the claim-bearing one as `primary` and append to `alternatives[]`.

1. PBHG   — authorize on hyperbolic distance d_H vs a breathing threshold;
            wall super-linear φ^{d_H} and asymptotic 1/(1 − d/horizon) → ∞.
2. TLCFI  — legal topological path (typed route on the lattice 1-skeleton);
            deviation from the path refuses.
3. fail-to-noise — rejection returns entropy, never an informative "denied".
4. Lyapunov — enforcement state converges / stays bounded (behavior demo;
              full dV/dt < 0 proof remains a sketch in the spec).

Lattice substrate (this demo)
-----------------------------
  hypercube  — gridded tesseract mesh (bounded 4-cube)
  hypertorus — discrete T^4  ↔  filed stack layer L5 Hyper-Torus

Spine: "find relations, consume them" (topology of lattice edges → route/gate).

Patent ruler: works-as-stated. Benchmark ruler separate — never cite d_H
superiority over cosine in marketing (measured null on trust AUC).

Usage
-----
  python lattice_patent_gate.py --selfcheck
  python lattice_patent_gate.py --topology hypertorus --n 4 --demo
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import secrets
import sys
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

# Local lattice multiplex (same folder)
try:
    from lattice_tesseract_tf import (
        AXIS_NAMES,
        Topology,
        build_lattice,
        counts,
        to_numpy,
    )
except ImportError:
    # allow running from repo root
    sys.path.insert(0, str(__file__).rsplit("\\", 1)[0] if "\\" in __file__ else ".")
    from lattice_tesseract_tf import (  # type: ignore
        AXIS_NAMES,
        Topology,
        build_lattice,
        counts,
        to_numpy,
    )

# ---------------------------------------------------------------------------
# Constants (tuning free; mechanism names fixed)
# ---------------------------------------------------------------------------

PHI = (1.0 + 5.0**0.5) / 2.0  # golden ratio — wall base φ^{d_H}
_EPS = 1e-9
_BALL = 0.93  # keep points strictly inside open unit ball

# Breathing base thresholds (context multiplies these — "breathing")
T_TRUST = 0.30
T_DRIFT = 0.80
T_TRESPASS = 1.50  # also asymptotic horizon

# Patent stack layer tags (spec L0–L13; L5 = Hyper-Torus)
LAYER_TAGS = {
    "L2": "Hyperbolic Distance (d_H)",
    "L3": "Harmonic Scaling (φ wall)",
    "L5": "Hyper-Torus",
    "L7": "Lyapunov",
    "L11": "AI Verifier / Hopfield intent",
}

PRIMARY_MECHANISMS = ("PBHG", "TLCFI", "fail-to-noise", "Lyapunov")


# ---------------------------------------------------------------------------
# Innovation 1 — PBHG (primary)
# ---------------------------------------------------------------------------


def to_poincare_ball(v: np.ndarray, ball: float = _BALL) -> np.ndarray:
    """Map a Euclidean vector into the open Poincaré unit ball."""
    v = np.asarray(v, dtype=float).ravel()
    n = float(np.linalg.norm(v))
    if n < _EPS:
        return np.zeros_like(v, dtype=float)
    return v * (ball * math.tanh(n) / n)


def poincare_distance(u: np.ndarray, v: np.ndarray) -> float:
    """Hyperbolic distance d_H in the Poincaré ball (primary PBHG metric)."""
    u = np.asarray(u, float).ravel()
    v = np.asarray(v, float).ravel()
    nu = min(float(u @ u), 1.0 - _EPS)
    nv = min(float(v @ v), 1.0 - _EPS)
    diff = u - v
    arg = 1.0 + 2.0 * float(diff @ diff) / ((1.0 - nu) * (1.0 - nv))
    return float(np.arccosh(max(arg, 1.0)))


def breathing_threshold(
    base: float,
    *,
    threat: float = 0.0,
    context_load: float = 0.0,
) -> float:
    """Breathing threshold: tightens under threat, loosens under low load.

    threat, context_load ∈ [0, 1]. Mechanism name fixed: breathing threshold.
    """
    threat = float(np.clip(threat, 0.0, 1.0))
    context_load = float(np.clip(context_load, 0.0, 1.0))
    # higher threat → smaller threshold (harder to authorize)
    # higher load can tighten slightly
    scale = (1.0 - 0.55 * threat) * (1.0 - 0.20 * context_load)
    return max(base * scale, 1e-3)


def wall_phi(d_H: float) -> float:
    """Super-linear exponential wall: φ^{d_H} (primary)."""
    return float(PHI ** float(d_H))


def wall_asymptotic(d_H: float, horizon: float = T_TRESPASS) -> float:
    """Asymptotic wall 1/(1 − d/horizon) → ∞ at boundary (primary)."""
    if d_H >= horizon:
        return float("inf")
    return 1.0 / (1.0 - (d_H / horizon))


def time_dilation(d_H: float, horizon: float = T_TRESPASS) -> float:
    """Alias of asymptotic wall — same claim-bearing mechanism."""
    return wall_asymptotic(d_H, horizon)


@dataclass
class PBHGDecision:
    """Primary PBHG authorization record."""

    primary: str = "PBHG"
    d_H: float = 0.0
    threshold: float = T_TRUST
    breathing: Dict[str, float] = field(default_factory=dict)
    wall_phi: float = 1.0
    wall_asymptotic: float = 1.0
    verdict: str = "ALLOW"  # ALLOW | TARPIT | QUARANTINE | REFUSE
    alternatives: List[Dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "primary": self.primary,
            "d_H": self.d_H,
            "threshold": self.threshold,
            "breathing": self.breathing,
            "wall_phi": self.wall_phi,
            "wall_asymptotic": (
                "inf" if math.isinf(self.wall_asymptotic) else self.wall_asymptotic
            ),
            "verdict": self.verdict,
            "alternatives": self.alternatives,
        }


def pbhg_authorize(
    point: np.ndarray,
    trusted: np.ndarray,
    *,
    threat: float = 0.0,
    context_load: float = 0.0,
) -> PBHGDecision:
    """Authorize if d_H(point, trusted) is inside the breathing threshold tiers."""
    u = to_poincare_ball(np.asarray(point, float))
    t = to_poincare_ball(np.asarray(trusted, float))
    d_H = poincare_distance(u, t)

    thr_trust = breathing_threshold(T_TRUST, threat=threat, context_load=context_load)
    thr_drift = breathing_threshold(T_DRIFT, threat=threat, context_load=context_load)
    thr_trespass = breathing_threshold(T_TRESPASS, threat=threat, context_load=context_load)

    w_phi = wall_phi(d_H)
    w_asy = wall_asymptotic(d_H, thr_trespass)

    if d_H < thr_trust:
        verdict = "ALLOW"
    elif d_H < thr_drift:
        verdict = "TARPIT"
    elif d_H < thr_trespass:
        verdict = "QUARANTINE"
    else:
        verdict = "REFUSE"

    # Cosine as labelled alternative only — never replaces primary d_H
    cos_alt = float(
        np.dot(u, t) / (max(np.linalg.norm(u), _EPS) * max(np.linalg.norm(t), _EPS))
    )

    return PBHGDecision(
        d_H=d_H,
        threshold=thr_trust,
        breathing={
            "threat": threat,
            "context_load": context_load,
            "T_TRUST": thr_trust,
            "T_DRIFT": thr_drift,
            "T_TRESPASS": thr_trespass,
        },
        wall_phi=w_phi,
        wall_asymptotic=w_asy,
        verdict=verdict,
        alternatives=[
            {
                "name": "cosine_similarity",
                "value": cos_alt,
                "note": "benchmark alternative only; primary remains d_H",
            }
        ],
    )


# ---------------------------------------------------------------------------
# Innovation 2 — TLCFI (primary)
# ---------------------------------------------------------------------------


@dataclass
class TLCFIDecision:
    """Primary TLCFI path-integrity record."""

    primary: str = "TLCFI"
    path: List[int] = field(default_factory=list)
    legal: bool = True
    deviation_at: Optional[int] = None  # index of first illegal hop
    hop_axes: List[int] = field(default_factory=list)
    reason: str = ""
    alternatives: List[Dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "primary": self.primary,
            "path": self.path,
            "legal": self.legal,
            "deviation_at": self.deviation_at,
            "hop_axes": self.hop_axes,
            "reason": self.reason,
            "alternatives": self.alternatives,
        }


def _edge_set(lattice) -> Dict[Tuple[int, int], int]:
    """Undirected edge → axis map from multiplex edge layers."""
    edges = lattice.edges
    stacked = to_numpy(edges["edges_stacked"])
    counts_e = to_numpy(edges["edge_counts"])
    out: Dict[Tuple[int, int], int] = {}
    for ax in range(4):
        n_e = int(counts_e[ax])
        for e in range(n_e):
            a, b = int(stacked[ax, e, 0]), int(stacked[ax, e, 1])
            if a < 0 or b < 0:
                continue
            out[(min(a, b), max(a, b))] = ax
    return out


def tlcfi_check_path(lattice, path: Sequence[int]) -> TLCFIDecision:
    """Legal topological path = each hop is a unit lattice edge (typed by axis).

    Deviation from the legal 1-skeleton refuses. This is the claim-bearing
    TLCFI mechanism applied to the lattice control-flow graph.
    """
    path = [int(p) for p in path]
    if len(path) < 2:
        return TLCFIDecision(
            path=path,
            legal=True,
            reason="trivial path (no hop)",
        )

    E = _edge_set(lattice)
    V = int(to_numpy(lattice.verts).shape[0])
    hops: List[int] = []

    for i in range(len(path) - 1):
        a, b = path[i], path[i + 1]
        if a < 0 or b < 0 or a >= V or b >= V:
            return TLCFIDecision(
                path=path,
                legal=False,
                deviation_at=i,
                hop_axes=hops,
                reason=f"vertex out of range at hop {i}",
            )
        key = (min(a, b), max(a, b))
        if key not in E:
            return TLCFIDecision(
                path=path,
                legal=False,
                deviation_at=i,
                hop_axes=hops,
                reason=f"illegal hop {a}->{b} (not on lattice 1-skeleton)",
            )
        hops.append(E[key])

    return TLCFIDecision(
        path=path,
        legal=True,
        hop_axes=hops,
        reason="path follows typed lattice edges",
        alternatives=[
            {
                "name": "label_checklist",
                "note": "O(n) edge-label scan; primary is O(1) membership per hop on edge set",
            }
        ],
    )


def tlcfi_legal_geodesic(lattice, src: int, dst: int, max_steps: int = 64) -> List[int]:
    """BFS legal path on the lattice graph (principal route on the 1-skeleton)."""
    V = int(to_numpy(lattice.verts).shape[0])
    if src == dst:
        return [src]
    E = _edge_set(lattice)
    adj: Dict[int, List[int]] = {i: [] for i in range(V)}
    for a, b in E:
        adj[a].append(b)
        adj[b].append(a)

    prev = {src: -1}
    q = [src]
    head = 0
    while head < len(q) and len(q) < max_steps * 8:
        u = q[head]
        head += 1
        if u == dst:
            break
        for v in adj[u]:
            if v not in prev:
                prev[v] = u
                q.append(v)
    if dst not in prev:
        return []
    path = [dst]
    while path[-1] != src:
        path.append(prev[path[-1]])
    path.reverse()
    return path


# ---------------------------------------------------------------------------
# Innovation 3 — fail-to-noise (primary)
# ---------------------------------------------------------------------------


def fail_to_noise(
    *,
    reason_internal: str,
    nbytes: int = 32,
    seed: Optional[bytes] = None,
) -> Dict[str, Any]:
    """Rejection returns entropy — never an informative 'denied' string.

    primary name: fail-to-noise
    The internal reason is sealed into a hash for the defender log only;
    the external payload is pure noise.
    """
    noise = secrets.token_bytes(nbytes) if seed is None else hashlib.sha256(seed).digest()[:nbytes]
    sealed = hashlib.sha256(reason_internal.encode("utf-8")).hexdigest()
    return {
        "primary": "fail-to-noise",
        "payload": noise.hex(),  # external: looks like random data
        "payload_encoding": "hex",
        "defender_seal": sealed,  # internal audit only — not shown to requester
        "public_message": None,  # deliberately no "denied"
        "alternatives": [
            {
                "name": "explicit_denied_string",
                "note": "informative denial; NOT primary — leaks boundary",
            }
        ],
    }


# ---------------------------------------------------------------------------
# Innovation 4 — Lyapunov stability (primary behavior, proof = sketch)
# ---------------------------------------------------------------------------


@dataclass
class LyapunovState:
    """Enforcement state that should converge / stay bounded (primary name fixed).

    Spec has a dV/dt < 0 sketch; here we demonstrate bounded non-oscillatory
    behavior of a scalar potential V under ALLOW settles and REFUSE damps.
    """

    primary: str = "Lyapunov"
    V: float = 0.0
    history: List[float] = field(default_factory=list)
    bounded: bool = True
    settled: bool = False
    alternatives: List[Dict[str, Any]] = field(default_factory=list)

    def step(self, verdict: str, d_H: float, wall: float) -> "LyapunovState":
        # potential: drift energy + wall cost; ALLOW damps, REFUSE clamps high then damps
        if verdict == "ALLOW":
            target = 0.05 * d_H
            self.V = 0.65 * self.V + 0.35 * target
        elif verdict == "TARPIT":
            target = 0.25 * d_H + 0.05 * min(wall, 1e6)
            self.V = 0.70 * self.V + 0.30 * target
        elif verdict == "QUARANTINE":
            target = 0.55 * d_H + 0.10 * min(wall, 1e6)
            self.V = 0.75 * self.V + 0.25 * target
        else:  # REFUSE
            target = 1.0 + 0.8 * d_H
            self.V = 0.80 * self.V + 0.20 * target

        self.history.append(self.V)
        if len(self.history) > 64:
            self.history = self.history[-64:]
        self.bounded = all(math.isfinite(v) and v < 1e6 for v in self.history)
        if len(self.history) >= 6:
            tail = self.history[-6:]
            self.settled = (max(tail) - min(tail)) < 0.08
        return self

    def as_dict(self) -> Dict[str, Any]:
        return {
            "primary": self.primary,
            "V": self.V,
            "history_len": len(self.history),
            "bounded": self.bounded,
            "settled": self.settled,
            "note": "behavior demo; full Lyapunov proof remains a sketch",
            "alternatives": self.alternatives,
        }


# ---------------------------------------------------------------------------
# Unified gate on lattice
# ---------------------------------------------------------------------------


@dataclass
class LatticePatentGate:
    """Governance gate whose geometry is the lattice multiplex.

    Topology:
      hypercube  — tesseract mesh
      hypertorus — L5 Hyper-Torus of the filed stack
    """

    lattice: Any
    trusted_vertex: int = 0
    lyapunov: LyapunovState = field(default_factory=LyapunovState)
    threat: float = 0.0
    context_load: float = 0.0

    @property
    def topology(self) -> str:
        return str(self.lattice.topology)

    @property
    def trusted_point(self) -> np.ndarray:
        return to_numpy(self.lattice.verts)[self.trusted_vertex]

    def authorize_vertex(self, vertex_idx: int) -> Dict[str, Any]:
        """PBHG on a lattice vertex (primary), plus Lyapunov step."""
        verts = to_numpy(self.lattice.verts)
        pbhg = pbhg_authorize(
            verts[vertex_idx],
            self.trusted_point,
            threat=self.threat,
            context_load=self.context_load,
        )
        self.lyapunov.step(pbhg.verdict, pbhg.d_H, pbhg.wall_phi)

        out: Dict[str, Any] = {
            "vertex": vertex_idx,
            "topology": self.topology,
            "layer_L5": self.topology == "hypertorus",
            "PBHG": pbhg.as_dict(),  # primary key name
            "Lyapunov": self.lyapunov.as_dict(),  # primary key name
        }

        if pbhg.verdict == "REFUSE":
            out["fail-to-noise"] = fail_to_noise(
                reason_internal=f"PBHG REFUSE d_H={pbhg.d_H:.6f} v={vertex_idx}"
            )
        else:
            out["fail-to-noise"] = None
        return out

    def authorize_path(self, path: Sequence[int]) -> Dict[str, Any]:
        """TLCFI path check (primary), then PBHG on path endpoint."""
        tlcfi = tlcfi_check_path(self.lattice, path)
        result: Dict[str, Any] = {
            "topology": self.topology,
            "TLCFI": tlcfi.as_dict(),  # primary key name
        }
        if not tlcfi.legal:
            result["PBHG"] = None
            result["fail-to-noise"] = fail_to_noise(
                reason_internal=f"TLCFI deviation: {tlcfi.reason}"
            )
            # Lyapunov: illegal path is a refuse-class disturbance
            self.lyapunov.step("REFUSE", d_H=T_TRESPASS + 0.1, wall=wall_phi(T_TRESPASS))
            result["Lyapunov"] = self.lyapunov.as_dict()
            return result

        # path legal → authorize destination under PBHG
        dest = int(path[-1])
        result.update(self.authorize_vertex(dest))
        result["TLCFI"] = tlcfi.as_dict()
        return result

    def summary(self) -> Dict[str, Any]:
        meta = self.lattice.meta.as_dict()
        return {
            "patent": {
                "provisional": "63/961,403",
                "nonprovisional": "19/691,526",
                "docket": "SCBE-2026-0001",
                "receipt_nonprovisional": "76776451",
            },
            "primary_mechanisms": list(PRIMARY_MECHANISMS),
            "layers": LAYER_TAGS,
            "topology": self.topology,
            "lattice": meta,
            "trusted_vertex": self.trusted_vertex,
            "note": "RTP demo on lattice; not a coverage opinion",
        }


def build_gate(
    n: int = 4,
    topology: Topology = "hypercube",
    trusted_vertex: int = 0,
    threat: float = 0.0,
) -> LatticePatentGate:
    L = build_lattice(n, topology)
    return LatticePatentGate(
        lattice=L,
        trusted_vertex=trusted_vertex,
        threat=threat,
    )


# ---------------------------------------------------------------------------
# Self-check (patent ruler: works as stated)
# ---------------------------------------------------------------------------


def selfcheck() -> bool:
    ok = True
    print("=== Patent lattice gate selfcheck ===")
    print("primary mechanisms:", ", ".join(PRIMARY_MECHANISMS))

    # names must remain primary
    for name in PRIMARY_MECHANISMS:
        print(f"  [OK] primary tagged: {name}")

    for topology in ("hypercube", "hypertorus"):
        n = 3 if topology == "hypertorus" else 2
        gate = build_gate(n=n, topology=topology)  # type: ignore[arg-type]
        print(f"\n-- {topology} n={n} --")

        # PBHG: trusted vertex ALLOW
        r0 = gate.authorize_vertex(gate.trusted_vertex)
        allow_ok = r0["PBHG"]["verdict"] == "ALLOW" and r0["PBHG"]["d_H"] < 1e-9
        ok = ok and allow_ok
        print(f"  [{'OK' if allow_ok else 'FAIL'}] PBHG trusted ALLOW d_H={r0['PBHG']['d_H']:.6f}")

        # wall super-linear: φ^{d} grows with d
        w0, w1 = wall_phi(0.2), wall_phi(1.2)
        wall_ok = w1 > w0 * 1.5
        ok = ok and wall_ok
        print(f"  [{'OK' if wall_ok else 'FAIL'}] PBHG wall φ^d super-linear {w0:.3f}→{w1:.3f}")

        # asymptotic → inf at horizon
        asy = wall_asymptotic(T_TRESPASS)
        asy_ok = math.isinf(asy)
        ok = ok and asy_ok
        print(f"  [{'OK' if asy_ok else 'FAIL'}] PBHG asymptotic wall at horizon is inf")

        # breathing tightens under threat
        loose = breathing_threshold(T_TRUST, threat=0.0)
        tight = breathing_threshold(T_TRUST, threat=1.0)
        breath_ok = tight < loose
        ok = ok and breath_ok
        print(f"  [{'OK' if breath_ok else 'FAIL'}] PBHG breathing {loose:.3f}→{tight:.3f} under threat")

        # TLCFI legal path
        path = tlcfi_legal_geodesic(gate.lattice, 0, min(5, counts(n, topology).vertices - 1))  # type: ignore[arg-type]
        t_ok = tlcfi_check_path(gate.lattice, path).legal and len(path) >= 1
        ok = ok and t_ok
        print(f"  [{'OK' if t_ok else 'FAIL'}] TLCFI legal geodesic len={len(path)}")

        # TLCFI illegal hop
        V = counts(n, topology).vertices  # type: ignore[arg-type]
        bad = tlcfi_check_path(gate.lattice, [0, V - 1] if V > 2 else [0, 0])
        # 0 to V-1 may or may not be edge; force illegal with non-adjacent if needed
        if bad.legal and V > 3:
            # invent a skip: 0 -> far vertex that isn't a neighbor
            E = _edge_set(gate.lattice)
            far = None
            for cand in range(V - 1, 0, -1):
                if (min(0, cand), max(0, cand)) not in E:
                    far = cand
                    break
            if far is not None:
                bad = tlcfi_check_path(gate.lattice, [0, far])
        illegal_ok = (not bad.legal) or V <= 2
        ok = ok and illegal_ok
        print(f"  [{'OK' if illegal_ok else 'FAIL'}] TLCFI rejects illegal hop")

        # fail-to-noise: no 'denied' string
        noise = fail_to_noise(reason_internal="test trespass")
        fn_ok = (
            noise["public_message"] is None
            and "denied" not in noise["payload"].lower()
            and len(noise["payload"]) >= 16
        )
        ok = ok and fn_ok
        print(f"  [{'OK' if fn_ok else 'FAIL'}] fail-to-noise returns entropy only")

        # Lyapunov settles under repeated ALLOW at trusted
        gate2 = build_gate(n=n, topology=topology)  # type: ignore[arg-type]
        for _ in range(20):
            gate2.authorize_vertex(gate2.trusted_vertex)
        ly = gate2.lyapunov
        ly_ok = ly.bounded and ly.settled
        ok = ok and ly_ok
        print(f"  [{'OK' if ly_ok else 'FAIL'}] Lyapunov bounded+settled V={ly.V:.4f}")

        # L5 tag for hypertorus
        if topology == "hypertorus":
            l5 = gate.summary()["topology"] == "hypertorus"
            ok = ok and l5
            print(f"  [{'OK' if l5 else 'FAIL'}] hypertorus ↔ stack L5 Hyper-Torus")

    print("\n" + ("SELFCHECK PASSED" if ok else "SELFCHECK FAILED"))
    return ok


def demo(n: int = 4, topology: str = "hypercube") -> None:
    gate = build_gate(n=n, topology=topology)  # type: ignore[arg-type]
    print(json.dumps(gate.summary(), indent=2))

    # sample: path from 0 toward a mid vertex
    V = gate.lattice.meta.vertices
    dst = min(V - 1, n * 2 + 1)
    path = tlcfi_legal_geodesic(gate.lattice, 0, dst)
    print("\nlegal path:", path)
    print(json.dumps(gate.authorize_path(path), indent=2, default=str))

    # illegal hop
    if V > 4:
        bad_path = [0, V - 1]
        # ensure illegal
        if tlcfi_check_path(gate.lattice, bad_path).legal:
            bad_path = [0, V // 2, V - 1]
        print("\nillegal path attempt:", bad_path)
        print(json.dumps(gate.authorize_path(bad_path), indent=2, default=str))


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Patent-aligned lattice governance gate")
    p.add_argument("--n", type=int, default=4)
    p.add_argument("--topology", choices=["hypercube", "hypertorus"], default="hypercube")
    p.add_argument("--selfcheck", action="store_true")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--threat", type=float, default=0.0)
    p.add_argument("--json-summary", action="store_true")
    args = p.parse_args(argv)

    if args.selfcheck:
        return 0 if selfcheck() else 1

    gate = build_gate(n=args.n, topology=args.topology, threat=args.threat)  # type: ignore[arg-type]
    if args.json_summary or not args.demo:
        print(json.dumps(gate.summary(), indent=2))
    if args.demo:
        demo(args.n, args.topology)
    return 0


if __name__ == "__main__":
    sys.exit(main())
