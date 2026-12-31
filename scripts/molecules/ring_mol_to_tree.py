#!/usr/bin/env python3
"""Encode molecules with rings as egg-stitch trees, plus their symmetry rewrites.

Every ring system hangs from an edge: one ring bond, its two atoms, and a ring
containing it. A molecule is encodable when collapsing each ring to a node
leaves a tree; spiro and bridged systems are not. Grammar:

  atom outside rings  (<att><n> E child...)      E: element, any charge appended (N+, O-)
  ring atom           (q<n>[cw|ccw] E child...)
  edge                (<att>E u <bond> v ring)
  ring                (R<k> b0 y1 b1 ... y<k-2> b<k-2>)
  ring bond           σ | δ | τ | α, or (<bond>J ring) when another ring shares it
  rev                 (rev X): X with every direction-dependent part flipped

<att> is m at the root, else s, d or t for the bond from the parent atom (to u,
for an edge); ring bonds are σ, δ, τ and α (aromatic) instead. <n> counts
children. A ring hanging on bond (p, q), listed in that order, runs from q
round to p: b0 joins q and y1, b<k-2> joins y<k-2> and p.
An edge's ring and any J ring in its bond slot both hang on (u, v).

Stereo is read along each atom's neighbour sequence:
  atom outside rings  children, then parent
  ring atom in a ring children, then previous and next in its ring's cycle
                      (p, q, y1, ..., y<k-2>), then its neighbour in a ring
                      hanging on an adjacent bond
  edge atom           children, then the parent (u only), then the other edge
                      atom, then its neighbour in the edge's ring, then its
                      neighbour in a ring hanging on an adjacent bond (or on
                      the edge's own bond)
Atoms outside rings carry chirality as child-order parity (always ccw). A ring
atom carries a cw/ccw label: its chirality read along its sequence, or, at a
three-neighbour end of a stereo double bond, a bit XORed into E/Z. E/Z: from
end u take the neighbour after v in u's sequence, from v the one two after u
(the only other one, for a two-neighbour end); they are cis unless exactly one
end is labelled cw. An unlabelled three-neighbour ring end leaves E/Z
unspecified.

Molecules are a seeded uniform sample of PubChem CIDs, cached in
scripts/molecules/ring_smiles_cache.json so regeneration needs no network.

Usage: python3 scripts/molecules/ring_mol_to_tree.py
"""
import json
import os
import random
import re
import sys
from dataclasses import dataclass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mol_to_tree as M  # noqa: E402
from rdkit import Chem  # noqa: E402
from rdkit import RDLogger  # noqa: E402

RDLogger.DisableLog("rdApp.*")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUTDIR = os.path.join(ROOT, "data/domains/ring-molecules")
CACHE = os.path.join(HERE, "ring_smiles_cache.json")

SEED = 0
SCRAMBLE_SEED = 1
TARGET = 100
MAX_HEAVY = 20
MAX_CID = 179_500_000  # just above PubChem's largest CID in late 2026
BATCH = 150

CW, CCW = Chem.ChiralType.CHI_TETRAHEDRAL_CW, Chem.ChiralType.CHI_TETRAHEDRAL_CCW
UNSET_BOND = (Chem.BondStereo.STEREONONE, Chem.BondStereo.STEREOANY)
RING_MARK = {1: "σ", 2: "δ", 3: "τ"}
BOND_TYPE = {"s": Chem.BondType.SINGLE, "d": Chem.BondType.DOUBLE, "t": Chem.BondType.TRIPLE,
             "σ": Chem.BondType.SINGLE, "δ": Chem.BondType.DOUBLE, "τ": Chem.BondType.TRIPLE,
             "α": Chem.BondType.AROMATIC}
FLIP = {"": "", "cw": "ccw", "ccw": "cw"}
ELEMENTS = M.ALLOWED | {"Si", "B"}
PLANAR_D3 = M.PLANAR_D3 | {"N+"}  # e.g. a nitro group's N


def element(atom):
    """An atom's element symbol with its formal charge appended: N+, O-, S++."""
    q = atom.GetFormalCharge()
    return atom.GetSymbol() + ("+" * q if q > 0 else "-" * -q)


@dataclass
class Atom:
    """An atom outside rings."""
    idx: int
    elem: str
    att: str
    children: list


@dataclass
class RingAtom:
    """An atom in a ring; its children are its neighbours across non-ring bonds."""
    idx: int
    elem: str
    label: str
    children: list


@dataclass
class Edge:
    """The ring bond u-v at the top of a ring system, with a ring containing it;
    `slot` is the bond, as in Ring.bonds."""
    att: str
    slot: tuple
    u: RingAtom
    v: RingAtom
    ring: "Ring"


@dataclass
class Ring:
    """A ring's atoms other than the two of the bond it hangs on; `bonds` are (mark, Ring or None)."""
    atoms: list
    bonds: list


def render(n):
    """S-expression for a node."""
    if isinstance(n, Atom):
        parts = [f"{n.att}{len(n.children)}", n.elem, *map(render, n.children)]
    elif isinstance(n, RingAtom):
        parts = [f"q{len(n.children)}{n.label}", n.elem, *map(render, n.children)]
    elif isinstance(n, Edge):
        parts = [f"{n.att}E", render(n.u), render_bond(n.slot), render(n.v), render(n.ring)]
    else:
        parts = [f"R{len(n.atoms) + 2}", render_bond(n.bonds[0])]
        for a, b in zip(n.atoms, n.bonds[1:]):
            parts += [render(a), render_bond(b)]
    return "(" + " ".join(parts) + ")"


def render_bond(b):
    """A bond slot: its mark, or a J-node holding the ring that hangs on it."""
    mark, ring = b
    return mark if ring is None else f"({mark}J {render(ring)})"


def flip(n):
    """What (rev n) denotes: labels flipped, rings reversed."""
    if isinstance(n, RingAtom):
        return RingAtom(n.idx, n.elem, FLIP[n.label], n.children)
    if isinstance(n, Ring):
        return Ring([flip(a) for a in reversed(n.atoms)], [flip_bond(b) for b in reversed(n.bonds)])
    raise ValueError(f"rev of {type(n).__name__}")


def flip_bond(b):
    """What (rev b) denotes for a bond slot."""
    mark, ring = b
    return mark, (None if ring is None else flip(ring))


def parse(s):
    """Inverse of `render`, applying any rev; atom ids are positions in `atom_nodes` order."""
    toks = re.findall(r"\(|\)|[^\s()]+", s)
    pos = 0

    def sexp():
        nonlocal pos
        tok = toks[pos]
        pos += 1
        if tok != "(":
            return tok
        out = []
        while toks[pos] != ")":
            out.append(sexp())
        pos += 1
        return out

    def bond(x):
        if isinstance(x, str):
            return x, None
        if x[0] == "rev":
            return flip_bond(bond(x[1]))
        return x[0][:-1], build(x[1])

    def build(t):
        head, rest = t[0], t[1:]
        if head == "rev":
            return flip(build(rest[0]))
        if m := re.fullmatch(r"([msdt])E", head):
            return Edge(m[1], bond(rest[1]), build(rest[0]), build(rest[2]), build(rest[3]))
        if re.fullmatch(r"R\d+", head):
            return Ring([build(x) for x in rest[1::2]], [bond(x) for x in rest[0::2]])
        if m := re.fullmatch(r"q\d+(cw|ccw)?", head):
            return RingAtom(None, rest[0], m[1] or "", [build(c) for c in rest[1:]])
        return Atom(None, rest[0], head[0], [build(c) for c in rest[1:]])

    tree = build(sexp())
    for i, n in enumerate(atom_nodes(tree)):
        n.idx = i
    return tree


def atom_nodes(n):
    """Every Atom and RingAtom under `n`, in a fixed order."""
    if isinstance(n, Edge):
        yield from atom_nodes(n.u)
        yield from atom_nodes(n.v)
        yield from atom_nodes(n.ring)
        if n.slot[1] is not None:
            yield from atom_nodes(n.slot[1])
    elif isinstance(n, Ring):
        for a in n.atoms:
            yield from atom_nodes(a)
        for _, r in n.bonds:
            if r is not None:
                yield from atom_nodes(r)
    else:
        yield n
        for c in n.children:
            yield from atom_nodes(c)


def structure(root):
    """(elements, bonds, neighbour sequences, ring-atom labels); see the module docstring."""
    elems, bonds, seqs, labels = {}, [], {}, {}

    def entry(c):
        return c.u.idx if isinstance(c, Edge) else c.idx

    def child(c, parent):
        if isinstance(c, Edge):
            edge(c, parent)
            return
        elems[c.idx] = c.elem
        bonds.append((parent, c.idx, c.att))
        seqs[c.idx] = [entry(x) for x in c.children] + [parent]
        for x in c.children:
            child(x, c.idx)

    def ring_atom(a, tail):
        elems[a.idx] = a.elem
        labels[a.idx] = a.label
        seqs[a.idx] = [entry(x) for x in a.children] + tail
        for x in a.children:
            child(x, a.idx)

    def ring(r, p, q, extra):
        path = [q, *(a.idx for a in r.atoms), p]
        for j, (mark, inner) in enumerate(r.bonds):
            x, z = path[j], path[j + 1]
            bonds.append((x, z, mark))
            if inner is not None:
                extra.setdefault(z, []).append(inner.atoms[0].idx)
                extra.setdefault(x, []).append(inner.atoms[-1].idx)
        for j, a in enumerate(r.atoms, 1):
            ring_atom(a, [path[j - 1], path[j + 1], *extra.get(a.idx, [])])
        for j, (_, inner) in enumerate(r.bonds):
            if inner is not None:
                ring(inner, path[j], path[j + 1], extra)

    def edge(e, parent):
        u, v = e.u.idx, e.v.idx
        if parent is not None:
            bonds.append((parent, u, e.att))
        mark, shared = e.slot
        bonds.append((u, v, mark))
        extra = {}
        ring(e.ring, u, v, extra)
        if shared is not None:
            extra.setdefault(v, []).append(shared.atoms[0].idx)
            extra.setdefault(u, []).append(shared.atoms[-1].idx)
            ring(shared, u, v, extra)
        ring_atom(e.u, [*([] if parent is None else [parent]), v, e.ring.atoms[-1].idx, *extra.get(u, [])])
        ring_atom(e.v, [u, e.ring.atoms[0].idx, *extra.get(v, [])])

    if isinstance(root, Edge):
        edge(root, None)
    else:
        elems[root.idx] = root.elem
        seqs[root.idx] = [entry(x) for x in root.children]
        for x in root.children:
            child(x, root.idx)
    return elems, bonds, seqs, labels


def ez_ref(seq, partner, rank):
    """The neighbour `rank` places after `partner` in a three-long sequence, or a
    two-long sequence's other member."""
    if len(seq) == 2:
        return next(x for x in seq if x != partner)
    return seq[(seq.index(partner) + rank) % 3]


def ez_pair(seqs, labels, u, v):
    """(a, d, cis): the encoding says neighbour a of u and d of v are cis iff `cis`.
    With one two-neighbour end, the three-neighbour end plays u."""
    flipped = (labels.get(u) == "cw") != (labels.get(v) == "cw")
    if len(seqs[u]) == 2 and len(seqs[v]) == 3:
        d, a = ez_ref(seqs[v], u, 1), ez_ref(seqs[u], v, 2)
    else:
        a, d = ez_ref(seqs[u], v, 1), ez_ref(seqs[v], u, 2)
    return a, d, not flipped


def ring_level_is_tree(mol):
    """True if contracting each ring to a node leaves a tree."""
    rings = [set(r) for r in mol.GetRingInfo().AtomRings()]
    rep = {a.GetIdx(): next((("r", k) for k, r in enumerate(rings) if a.GetIdx() in r), ("a", a.GetIdx()))
           for a in mol.GetAtoms()}
    edges = {frozenset((("r", i), ("r", j))) for i in range(len(rings)) for j in range(i) if rings[i] & rings[j]}
    edges |= {frozenset((rep[b.GetBeginAtomIdx()], rep[b.GetEndAtomIdx()])) for b in mol.GetBonds() if not b.IsInRing()}
    return len(edges) == len(set(rep.values())) - 1


def prepare(smiles, max_heavy):
    """Parse an isomeric SMILES into an encodable mol with explicit Hs, or None."""
    if not smiles or "." in smiles:
        return None
    mol = Chem.MolFromSmiles(smiles)
    if mol is None or (max_heavy is not None and mol.GetNumAtoms() > max_heavy):
        return None
    if any(a.GetSymbol() not in ELEMENTS or a.GetIsotope() for a in mol.GetAtoms()):
        return None
    mol = Chem.AddHs(mol)
    rings = [set(r) for r in mol.GetRingInfo().AtomRings()]
    for i in range(len(rings)):
        for j in range(i):
            shared = rings[i] & rings[j]
            if shared and (len(shared) != 2 or mol.GetBondBetweenAtoms(*shared) is None):
                return None
    if not ring_level_is_tree(mol):
        return None
    for b in mol.GetBonds():
        if b.GetStereo() not in UNSET_BOND and b.GetBeginAtom().GetDegree() == b.GetEndAtom().GetDegree() == 2:
            return None
    return mol


def encode(mol, rng=None):
    """Rooted node tree for a `prepare`d mol, stereo included. With `rng`, the
    root, each ring system's edge and every child order are random."""
    rings = [list(r) for r in mol.GetRingInfo().AtomRings()]
    ring_edges = [{frozenset((r[j], r[(j + 1) % len(r)])) for j in range(len(r))} for r in rings]
    ring_of = {a.GetIdx(): [k for k, r in enumerate(rings) if a.GetIdx() in r] for a in mol.GetAtoms()}
    rank = list(Chem.CanonicalRankAtoms(mol, includeChirality=True))
    done = set()

    def pick(xs):
        return rng.choice(xs) if rng else min(xs, key=rank.__getitem__)

    def mark(i, j):
        return M.BOND_MARK[M.bond_order(mol.GetBondBetweenAtoms(i, j))]

    def ring_mark(i, j):
        b = mol.GetBondBetweenAtoms(i, j)
        return "α" if b.GetIsAromatic() else RING_MARK[M.bond_order(b)]

    def in_ring(i, j):
        return mol.GetBondBetweenAtoms(i, j).IsInRing()

    def nbrs(i, skip):
        out = [b.GetOtherAtomIdx(i) for b in mol.GetAtomWithIdx(i).GetBonds() if b.GetOtherAtomIdx(i) != skip]
        if rng:
            rng.shuffle(out)
        return out

    def child(n, frm):
        return edge(n, frm) if ring_of[n] else atom(n, frm)

    def atom(i, parent):
        att = "m" if parent is None else mark(parent, i)
        return Atom(i, element(mol.GetAtomWithIdx(i)), att, [child(n, i) for n in nbrs(i, parent)])

    def ring_atom(i, parent):
        kids = [child(n, i) for n in nbrs(i, parent) if not in_ring(i, n)]
        return RingAtom(i, element(mol.GetAtomWithIdx(i)), "", kids)

    def edge(u, parent):
        v = pick([n for n in nbrs(u, None) if in_ring(u, n)])
        ks = [k for k, es in enumerate(ring_edges) if frozenset((u, v)) in es]
        main = rng.choice(ks) if rng else ks[0]
        done.add(main)
        eu, ev = ring_atom(u, parent), ring_atom(v, None)
        att = "m" if parent is None else mark(parent, u)
        return Edge(att, slot(u, v, main), eu, ev, ring(main, u, v))

    def ring(k, p, q):
        cyc, n = rings[k], len(rings[k])
        j = cyc.index(q)
        path = [cyc[(j + t) % n] for t in range(n)]
        if path[-1] != p:
            path = [cyc[(j - t) % n] for t in range(n)]
        atoms = [ring_atom(i, None) for i in path[1:-1]]
        return Ring(atoms, [slot(path[t], path[t + 1], k) for t in range(n - 1)])

    def slot(x, z, k):
        others = [s for s, es in enumerate(ring_edges) if s != k and s not in done and frozenset((x, z)) in es]
        if not others:
            return ring_mark(x, z), None
        done.add(others[0])
        return ring_mark(x, z), ring(others[0], x, z)

    heavy = [a.GetIdx() for a in mol.GetAtoms() if a.GetAtomicNum() > 1]
    outside = [i for i in heavy if not ring_of[i]]
    if rng:
        start = rng.choice(heavy)
        root = edge(start, None) if ring_of[start] else atom(start, None)
    else:
        root = atom(pick(outside), None) if outside else edge(pick(heavy), None)
    fix_stereo(mol, root)
    return root


def fix_stereo(mol, root):
    """Set ring-atom labels and order children outside rings so the tree spells mol's stereo."""
    nodes = {n.idx: n for n in atom_nodes(root)}
    seqs = structure(root)[2]
    for a in mol.GetAtoms():
        if a.GetChiralTag() not in (CW, CCW):
            continue
        i = a.GetIdx()
        ccw = (a.GetChiralTag() == CCW) != M.is_odd([b.GetOtherAtomIdx(i) for b in a.GetBonds()], seqs[i])
        if isinstance(nodes[i], RingAtom):
            nodes[i].label = "ccw" if ccw else "cw"
        elif not ccw:
            kids = nodes[i].children
            kids[0], kids[1] = kids[1], kids[0]
            seqs = structure(root)[2]
    for b in mol.GetBonds():
        if b.GetStereo() in UNSET_BOND:
            continue
        u, v = b.GetBeginAtomIdx(), b.GetEndAtomIdx()
        su, sv = b.GetStereoAtoms()
        bits = [x for x in (u, v) if isinstance(nodes[x], RingAtom) and mol.GetAtomWithIdx(x).GetDegree() == 3]
        for x in bits:
            nodes[x].label = nodes[x].label or "ccw"
        labels = {x: nodes[x].label for x in bits}
        a_, d_, cis = ez_pair(seqs, labels, u, v)
        want_cis = b.GetStereo() in (Chem.BondStereo.STEREOZ, Chem.BondStereo.STEREOCIS)
        if ((cis != (a_ != su)) != (d_ != sv)) == want_cis:
            continue
        if bits:
            nodes[bits[0]].label = FLIP[nodes[bits[0]].label]
        else:
            carrier = next(x for x in (u, v) if mol.GetAtomWithIdx(x).GetDegree() == 3)
            kids = nodes[carrier].children
            kids[0], kids[1] = kids[1], kids[0]
            seqs = structure(root)[2]


def to_mol(root):
    """RDKit mol for a node tree, atom i at index i, with every stereo element the tree specifies."""
    elems, bonds, seqs, labels = structure(root)
    rw = Chem.RWMol()
    for i in sorted(elems):
        a = Chem.Atom(elems[i].rstrip("+-"))
        a.SetFormalCharge(elems[i].count("+") - elems[i].count("-"))
        a.SetNoImplicit(True)
        rw.AddAtom(a)
    for u, v, mark in bonds:
        rw.AddBond(u, v, BOND_TYPE[mark])
        if mark == "α":
            rw.GetBondBetweenAtoms(u, v).SetIsAromatic(True)
            rw.GetAtomWithIdx(u).SetIsAromatic(True)
            rw.GetAtomWithIdx(v).SetIsAromatic(True)
    m = rw.GetMol()
    Chem.SanitizeMol(m)

    def odd(i):
        return M.is_odd([b.GetOtherAtomIdx(i) for b in m.GetAtomWithIdx(i).GetBonds()], seqs[i])

    def end_kind(i):
        deg = m.GetAtomWithIdx(i).GetDegree()
        if deg != 3:
            return "none"
        if i in labels:
            return "bit" if labels[i] else "blank"
        return "free"

    for si in Chem.FindPotentialStereo(m):
        i = si.centeredOn
        if si.type == Chem.StereoType.Atom_Tetrahedral:
            if i not in labels:
                m.GetAtomWithIdx(i).SetChiralTag(CW if odd(i) else CCW)
            elif labels[i]:
                m.GetAtomWithIdx(i).SetChiralTag(CCW if (labels[i] == "ccw") != odd(i) else CW)
        elif si.type == Chem.StereoType.Bond_Double:
            b = m.GetBondWithIdx(i)
            u, v = b.GetBeginAtomIdx(), b.GetEndAtomIdx()
            kinds = {end_kind(u), end_kind(v)}
            if "blank" in kinds or not kinds & {"free", "bit"}:
                continue
            a_, d_, cis = ez_pair(seqs, labels, u, v)
            b.SetStereoAtoms(a_, d_)
            b.SetStereo(Chem.BondStereo.STEREOCIS if cis else Chem.BondStereo.STEREOTRANS)
    Chem.SetDoubleBondNeighborDirections(m)
    return m


def roundtrip_ok(mol, root):
    """True if decoding `root`'s S-expression gives back `mol`'s stereo where mol specifies it."""
    tree = parse(render(root))
    for t, e in zip(atom_nodes(tree), atom_nodes(root)):
        t.idx = e.idx
    dec = to_mol(tree)
    for a in mol.GetAtoms():
        if a.GetChiralTag() not in (CW, CCW):
            dec.GetAtomWithIdx(a.GetIdx()).SetChiralTag(Chem.ChiralType.CHI_UNSPECIFIED)
    for b in mol.GetBonds():
        if b.GetStereo() in UNSET_BOND:
            dec.GetBondBetweenAtoms(b.GetBeginAtomIdx(), b.GetEndAtomIdx()).SetStereo(Chem.BondStereo.STEREONONE)
    for b in dec.GetBonds():
        b.SetBondDir(Chem.BondDir.NONE)
    Chem.SetDoubleBondNeighborDirections(dec)
    return Chem.MolToInchi(Chem.RemoveHs(mol)) == Chem.MolToInchi(Chem.RemoveHs(dec))


# ─── rules ────────────────────────────────────────────────────────────────────

def vs(name, n, start=0):
    """Metavariables ?name<start> ... ?name<start+n-1>."""
    return [f"?{name}{i}" for i in range(start, start + n)]


def sx(*parts):
    """An S-expression from strings and lists of strings."""
    flat = [x for p in parts for x in (p if isinstance(p, list) else [p])]
    return "(" + " ".join(flat) + ")"


def rev(x):
    return f"(rev {x})"


def acyclic_rules(mols):
    """mol_to_tree.py's rules for atoms outside rings, with heads counting children."""
    bond_types, sp3, term = set(), set(), set()
    for mol in mols:
        for bond in mol.GetBonds():
            a, c = bond.GetBeginAtom(), bond.GetEndAtom()
            if a.IsInRing() or c.IsInRing():
                continue
            order = M.bond_order(bond)
            bond_types.add((min(a.GetDegree(), c.GetDegree()), order, max(a.GetDegree(), c.GetDegree())))
            for end, other in ((a, c), (c, a)):
                if order >= 2 and other.GetDegree() == 1 and end.GetDegree() >= 3:
                    term.add((order, end.GetDegree(), element(end)))
        for atom in mol.GetAtoms():
            if not atom.IsInRing() and all(b.GetBondType() == Chem.BondType.SINGLE for b in atom.GetBonds()):
                sp3.add(atom.GetDegree())
    out = []
    for i, order, j in sorted(bond_types):
        mk, xs, ys = M.BOND_MARK[order], vs("x", i - 1), vs("y", j - 1)
        out.append(f"reroot_{mk}_{i}_{j}: {sx(f'm{i}', '?e', xs, sx(f'{mk}{j - 1}', '?f', ys))} <=> "
                   f"{sx(f'm{j}', '?f', ys, sx(f'{mk}{i - 1}', '?e', xs))}")
    for d in sorted(sp3):
        out += M.perm_rules(f"m{d}", d, {4: "A4", 3: "C3", 2: "swap"}.get(d))
        if d == 4:
            out += M.perm_rules("s3", 3, "C3")
        if d >= 3:
            out.append(M.dup_swap_rule(f"m{d}", d))
        if d - 1 >= 3:
            out.append(M.dup_swap_rule(f"s{d - 1}", d - 1))
    for order, deg in sorted({(o, d) for o, d, _ in term}):
        mk, kids = M.BOND_MARK[order], vs("n", deg - 1)
        head = f"{mk}{deg - 1}"

        def term_rule(name, lhs, rhs, c="?c"):
            out.append(f"{name}: {sx('m1', '?p', sx(head, c, lhs))} => {sx('m1', '?p', sx(head, c, rhs))}")

        if (order, deg) == (2, 3):
            for elem in sorted({e for o, d, e in term if (o, d) == (2, 3)} & PLANAR_D3):
                term_rule(f"comm_term_{head}_{elem}", kids, kids[::-1], elem)
        elif (order, deg) == (2, 4):
            term_rule(f"rot_term_{head}", kids, kids[1:] + kids[:1])
            term_rule(f"comm_term_{head}_dup", kids[:2] + kids[1:2], [kids[1], kids[0], kids[1]])
        else:
            for k in range(deg - 2):
                term_rule(f"comm_term_{head}_{k}", kids, kids[:k] + [kids[k + 1], kids[k]] + kids[k + 2:])
    return out


def ring_listing(bonds, atoms):
    """Interleave a ring's bond slots and atoms: b0 y1 b1 ... y<k-2> b<k-2>."""
    return [bonds[0], *(x for a, b in zip(atoms, bonds[1:]) for x in (a, b))]


def ring_rules(shapes):
    """Rules for ring atoms, rev, edges, and moving the root across ring-system boundaries."""
    sizes, marks, edge_atts, max_n, attach = shapes
    labels = ["", "cw", "ccw"]
    out = []
    for n in range(2, max_n + 1):
        kids = vs("c", n)
        for t in range(n - 1):
            swapped = kids[:t] + [kids[t + 1], kids[t]] + kids[t + 2:]
            for lab in labels:
                out.append(f"comm_q{n}{lab}_{t}: {sx(f'q{n}{lab}', '?e', kids)} => {sx(f'q{n}{FLIP[lab]}', '?e', swapped)}")
    for n in range(max_n + 1):
        for lab in labels:
            kids = vs("c", n)
            out.append(f"rev_q{n}{lab}: {rev(sx(f'q{n}{lab}', '?e', kids))} => {sx(f'q{n}{FLIP[lab]}', '?e', kids)}")
    for mk in sorted(marks):
        out.append(f"rev_{mk}: {rev(mk)} => {mk}")
        out.append(f"rev_{mk}J: {rev(sx(f'{mk}J', '?r'))} => {sx(f'{mk}J', rev('?r'))}")
    for att in sorted(edge_atts):
        for mk in sorted(marks):
            out.append(f"swap_{att}E_{mk}J: {sx(f'{att}E', '?u', sx(f'{mk}J', '?B'), '?v', '?A')} => "
                       f"{sx(f'{att}E', rev('?u'), sx(f'{mk}J', '?A'), rev('?v'), '?B')}")
    for k in sorted(sizes):
        b, y = vs("b", k - 1), vs("y", k - 2, 1)
        ring = sx(f"R{k}", ring_listing(b, y))
        out.append(f"rev_R{k}: {rev(ring)} => "
                   f"{sx(f'R{k}', ring_listing([rev(x) for x in b[::-1]], [rev(x) for x in y[::-1]]))}")
        # Keep u, move v to u's other neighbour in the ring: the ring reverses.
        reflected = sx(f"R{k}", ring_listing([*(rev(x) for x in b[-2::-1]), rev("?M")],
                                             [*(rev(x) for x in y[-2::-1]), rev("?v")]))
        for att in sorted(edge_atts):
            out.append(f"reflect_{att}E_R{k}: {sx(f'{att}E', '?u', '?M', '?v', ring)} => "
                       f"{sx(f'{att}E', rev('?u'), rev(b[-1]), rev(y[-1]), reflected)}")
        # At the root, move the edge one bond along the ring: (u, v) becomes (v, y1).
        rotated = sx(f"R{k}", ring_listing([*b[1:], "?M"], [*y[1:], rev("?u")]))
        out.append(f"rot_mE_R{k}: {sx('mE', '?u', '?M', '?v', ring)} => {sx('mE', rev('?v'), b[0], y[0], rotated)}")
    for i, mk, n, lab in sorted(attach["atom"]):
        xs, cs = vs("x", i - 1), vs("c", n)
        lhs = sx(f"m{i}", "?e", xs, sx(f"{mk}E", sx(f"q{n}{lab}", "?f", cs), "?M", "?v", "?A"))
        rhs = sx("mE", sx(f"q{n + 1}{lab}", "?f", cs, sx(f"{mk}{i - 1}", "?e", xs)), "?M", "?v", "?A")
        out.append(f"reroot_{i}_{mk}E_q{n}{lab}: {lhs} <=> {rhs}")
    for (n, lab), mk, (n2, lab2) in sorted(attach["ring"]):
        cs, ds = vs("c", n), vs("d", n2)
        inner = sx(f"{mk}E", sx(f"q{n2}{lab2}", "?g", ds), "?N", "?w", "?A2")
        lhs = sx("mE", sx(f"q{n + 1}{lab}", "?f", cs, inner), "?M", "?v", "?A")
        outer = sx(f"{mk}E", sx(f"q{n}{lab}", "?f", cs), "?M", "?v", "?A")
        rhs = sx("mE", sx(f"q{n2 + 1}{lab2}", "?g", ds, outer), "?N", "?w", "?A2")
        out.append(f"reroot_q{n}{lab}_{mk}_q{n2}{lab2}: {lhs} <=> {rhs}")
    return out


def rule_shapes(mols, trees):
    """What the ring rules range over: ring sizes, bond marks, edge attachments,
    the largest ring-atom child count, and the exocyclic bonds a root can cross."""
    sizes, marks, atts, max_n = set(), set(), {"m"}, 0
    labelled = set()

    def walk(x):
        if isinstance(x, Edge):
            atts.add(x.att)
            marks.add(x.slot[0])
            for c in (x.u, x.v, x.ring, *([] if x.slot[1] is None else [x.slot[1]])):
                walk(c)
        elif isinstance(x, Ring):
            sizes.add(len(x.atoms) + 2)
            for a in x.atoms:
                walk(a)
            for mk, inner in x.bonds:
                marks.add(mk)
                if inner is not None:
                    walk(inner)
        else:
            for c in x.children:
                walk(c)

    for t in trees:
        walk(t)
        for n in atom_nodes(t):
            if isinstance(n, RingAtom):
                max_n = max(max_n, len(n.children) + 1)
                if n.label:
                    labelled.add((id(t), n.idx))
    attach = {"atom": set(), "ring": set()}
    for mol, t in zip(mols, trees):
        def side(a):
            exo = sum(not b.IsInRing() for b in a.GetBonds())
            return [(exo - 1, lab) for lab in (["cw", "ccw"] if (id(t), a.GetIdx()) in labelled else [""])]
        for bond in mol.GetBonds():
            if bond.IsInRing():
                continue
            a, c = bond.GetBeginAtom(), bond.GetEndAtom()
            mk = M.BOND_MARK[M.bond_order(bond)]
            for x, w in ((a, c), (c, a)):
                if w.IsInRing() and not x.IsInRing():
                    attach["atom"] |= {(x.GetDegree(), mk, *s) for s in side(w)}
            if a.IsInRing() and c.IsInRing():
                attach["ring"] |= {(s1, mk, s2) for s1 in side(a) for s2 in side(c)}
    return sizes, marks, atts, max_n, attach


# ─── merge cases ──────────────────────────────────────────────────────────────

# (name, SMILES a, SMILES b): pairs whose spellings must merge in the saturated
# e-graph exactly when a and b are the same molecule (tests/ring_merge_test.rs).
MERGE_CASES = [
    ("toluene", "Cc1ccccc1", "Cc1ccccc1"),
    ("naphthalene", "c1ccc2ccccc2c1", "c1ccc2ccccc2c1"),
    ("biphenyl", "c1ccc(cc1)-c1ccccc1", "c1ccc(cc1)-c1ccccc1"),
    ("(S)-2-methyltetrahydrofuran", "C[C@H]1CCCO1", "C[C@H]1CCCO1"),
    ("trans-decalin", "C1CC[C@H]2CCCC[C@@H]2C1", "C1CC[C@H]2CCCC[C@@H]2C1"),
    ("(E)-cyclooctene", "C1CCC/C=C/CC1", "C1CCC/C=C/CC1"),
    ("(E)-2-methylcyclohexanone oxime", "CC\\1CCCC/C1=N/O", "CC\\1CCCC/C1=N/O"),
    ("nitrobenzene", "O=[N+]([O-])c1ccccc1", "O=[N+]([O-])c1ccccc1"),
    ("phenylboronic acid", "OB(O)c1ccccc1", "OB(O)c1ccccc1"),
    ("enantiomers of 2-methyltetrahydrofuran", "C[C@H]1CCCO1", "C[C@@H]1CCCO1"),
    ("cis- vs trans-decalin", "C1CC[C@H]2CCCC[C@H]2C1", "C1CC[C@H]2CCCC[C@@H]2C1"),
    ("(E)- vs (Z)-cyclooctene", "C1CCC/C=C/CC1", "C1CCC/C=C\\CC1"),
    ("(E)- vs (Z)-oxime", "CC\\1CCCC/C1=N/O", "CC\\1CCCC/C1=N\\O"),
    ("ortho- vs meta-xylene", "Cc1ccccc1C", "Cc1cccc(C)c1"),
]


def write_merge_cases(path):
    """Two random spellings per MERGE_CASES pair, plus rules generated for exactly
    those molecules, as `<path>.json` and `<path>.rewrites`."""
    cases, mols, spellings = [], [], []
    for name, smi_a, smi_b in MERGE_CASES:
        a, b = prepare(smi_a, None), prepare(smi_b, None)
        same = Chem.MolToInchi(Chem.RemoveHs(a)) == Chem.MolToInchi(Chem.RemoveHs(b))
        seed = 0
        while True:
            ta, tb = encode(a, random.Random(2 * seed)), encode(b, random.Random(2 * seed + 1))
            if render(ta) != render(tb):
                break
            seed += 1
        assert roundtrip_ok(a, ta) and roundtrip_ok(b, tb), name
        cases.append({"name": name, "merge": same, "a": render(ta), "b": render(tb)})
        mols += [a, b]
        spellings += [ta, tb]
    rules = acyclic_rules(mols) + ring_rules(rule_shapes(mols, [encode(m) for m in mols] + spellings))
    with open(f"{path}.json", "w", encoding="utf-8") as fh:
        json.dump(cases, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    with open(f"{path}.rewrites", "w", encoding="utf-8") as fh:
        fh.write("// AUTO-GENERATED by scripts/molecules/ring_mol_to_tree.py -- do not edit by hand.\n")
        fh.write("\n".join(rules) + "\n")


# ─── corpus ───────────────────────────────────────────────────────────────────

def sample_mols(cache, target, max_heavy):
    """Encodable mols from a seeded uniform sample of PubChem CIDs, first `target` distinct."""
    rng = random.Random(SEED)
    mols, seen = [], set()
    while len(mols) < target:
        batch = [rng.randint(1, MAX_CID) for _ in range(BATCH)]
        M.fetch_cid_batch(batch, cache)
        for cid in batch:
            mol = prepare(cache.get(f"cid:{cid}"), max_heavy)
            if mol is None or (key := Chem.MolToSmiles(Chem.RemoveHs(mol))) in seen:
                continue
            seen.add(key)
            mols.append(mol)
            if len(mols) == target:
                break
    return mols


def main():
    cache = {}
    if os.path.exists(CACHE):
        with open(CACHE) as fh:
            cache = json.load(fh)
    mols = sample_mols(cache, TARGET, MAX_HEAVY)
    with open(CACHE, "w") as fh:
        json.dump(cache, fh, indent=2, sort_keys=True)
        fh.write("\n")

    trees = [encode(mol) for mol in mols]
    rng = random.Random(SCRAMBLE_SEED)
    scrambled = [encode(mol, rng) for mol in mols]
    bad = [Chem.MolToSmiles(Chem.RemoveHs(m)) for m, t, s in zip(mols, trees, scrambled)
           if not (roundtrip_ok(m, t) and roundtrip_ok(m, s))]
    if bad:
        raise SystemExit(f"{len(bad)} molecules do not round-trip, e.g. {bad[:3]}")

    rules = acyclic_rules(mols) + ring_rules(rule_shapes(mols, trees + scrambled))
    lines = [
        "// AUTO-GENERATED by scripts/molecules/ring_mol_to_tree.py -- do not edit by hand.",
        "// Grammar and stereo conventions: see that script's docstring. Every rule keeps",
        "// each atom's neighbour sequence up to an even permutation, or wraps the atom",
        "// in rev, which flips its label.",
        *rules,
    ]
    os.makedirs(OUTDIR, exist_ok=True)
    for name, ts in (("ring_molecules", trees), ("ring_molecules.scram", scrambled)):
        with open(os.path.join(OUTDIR, f"{name}.json"), "w", encoding="utf-8") as fh:
            json.dump([render(t) for t in ts], fh, indent=2, ensure_ascii=False)
            fh.write("\n")
    with open(os.path.join(OUTDIR, "ring_molecules.rewrites"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    write_merge_cases(os.path.join(ROOT, "data/test/ring_merge"))
    print(f"wrote {len(trees)} molecules (canonical and scrambled) and {len(rules)} rules")


if __name__ == "__main__":
    main()
