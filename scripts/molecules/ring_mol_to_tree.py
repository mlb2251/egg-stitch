#!/usr/bin/env python3
"""Encode molecules with rings as egg-stitch trees, plus their symmetry rewrites.

A ring is one node, so a molecule is encodable when collapsing each ring to a
node leaves a tree. Separate rings and rings fused along one shared bond are
supported; spiro and bridged systems are not. Grammar:

  atom outside rings  (<pb><deg> E child...)                as in mol_to_tree.py
  ring                (<pb>R<k> <o> a0 b0 a1 b1 ... a<k-1> b<k-1>)
  fused ring          (F<k> <o> b0 y1 b1 ... y<k-2> b<k-2>)
  ring atom           (q<n>[cw|ccw] E child...)
  bond                s | d | t | a, or (J<mark> F-node) when a fused ring shares it

<pb> is m for the root, else the mark of the bond to the parent atom, which is
bonded to a0. b_i joins a_i and a_(i+1 mod k). A ring atom's children are its
neighbours across non-ring bonds. <o> is fwd when the listed order is the ring's
true orientation and rev when it is the reverse, so reflection is one generic
rule. A fused ring shares bond s1-s2 with its parent ring, s1 first in the
parent's true orientation, and its own true orientation runs s1, y1, ...,
y<k-2>, s2.

Stereo: atoms outside rings keep mol_to_tree.py's child-order parity. A ring
atom may have no free child order (a fusion carbon with one H), so it carries an
explicit label: its RDKit tag read along its `structure` sequence, which uses
true orientations and so survives reflection. E/Z needs an end outside rings
with three neighbours to carry it.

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
TARGET = 100
MAX_HEAVY = 20
MAX_CID = 179_500_000  # just above PubChem's largest CID in late 2026
BATCH = 150

CW, CCW = Chem.ChiralType.CHI_TETRAHEDRAL_CW, Chem.ChiralType.CHI_TETRAHEDRAL_CCW
UNSET_BOND = (Chem.BondStereo.STEREONONE, Chem.BondStereo.STEREOANY)
BOND_TYPE = {"s": Chem.BondType.SINGLE, "d": Chem.BondType.DOUBLE,
             "t": Chem.BondType.TRIPLE, "a": Chem.BondType.AROMATIC}


@dataclass
class Atom:
    """An atom outside rings; `head` is `<pb><deg>`."""
    idx: int
    elem: str
    head: str
    children: list


@dataclass
class RingAtom:
    """An atom in a ring; its children are neighbours across non-ring bonds."""
    idx: int
    elem: str
    label: str  # "", "cw" or "ccw"
    children: list


@dataclass
class Ring:
    """An R-node when `pb` is set, else an F-node; `bonds` are (mark, F-node or None)."""
    pb: str | None
    orient: str
    atoms: list
    bonds: list


def render(n):
    """S-expression for a node."""
    if isinstance(n, Atom):
        parts = [n.head, n.elem, *map(render, n.children)]
    elif isinstance(n, RingAtom):
        parts = [f"q{len(n.children)}{n.label}", n.elem, *map(render, n.children)]
    elif n.pb is not None:
        parts = [f"{n.pb}R{len(n.atoms)}", n.orient]
        for a, b in zip(n.atoms, n.bonds):
            parts += [render(a), render_bond(b)]
    else:
        parts = [f"F{len(n.atoms) + 2}", n.orient, render_bond(n.bonds[0])]
        for a, b in zip(n.atoms, n.bonds[1:]):
            parts += [render(a), render_bond(b)]
    return "(" + " ".join(parts) + ")"


def render_bond(b):
    """A bond slot: its mark, or a J-node holding the fused ring that shares it."""
    mark, fused = b
    return mark if fused is None else f"(J{mark} {render(fused)})"


def parse(s):
    """Inverse of `render`; atom ids are their positions in `atom_nodes` order."""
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
        return (x, None) if isinstance(x, str) else (x[0][1:], build(x[1]))

    def build(t):
        head, rest = t[0], t[1:]
        if m := re.fullmatch(r"([msdt])R\d+", head):
            items = rest[1:]
            return Ring(m[1], rest[0], [build(x) for x in items[0::2]], [bond(x) for x in items[1::2]])
        if re.fullmatch(r"F\d+", head):
            items = rest[1:]
            return Ring(None, rest[0], [build(x) for x in items[1::2]], [bond(x) for x in items[0::2]])
        if m := re.fullmatch(r"q\d+(cw|ccw)?", head):
            return RingAtom(None, rest[0], m[1] or "", [build(c) for c in rest[1:]])
        return Atom(None, rest[0], head, [build(c) for c in rest[1:]])

    tree = build(sexp())
    for i, n in enumerate(atom_nodes(tree)):
        n.idx = i
    return tree


def atom_nodes(n):
    """Every Atom and RingAtom under `n`, in a fixed order."""
    if isinstance(n, Ring):
        for a in n.atoms:
            yield from atom_nodes(a)
        for _, f in n.bonds:
            if f is not None:
                yield from atom_nodes(f)
    else:
        yield n
        for c in n.children:
            yield from atom_nodes(c)


def structure(root):
    """(elements, bonds, seqs, ring-atom labels): seqs[i] lists atom i's
    neighbours in the order its stereo is read. An atom outside rings: children,
    then parent. A ring atom: children, then the ring's parent atom (if it is
    a0), then the previous and next ring atoms in true orientation, then its
    neighbour in a fused child ring."""
    elems, bonds, seqs, labels = {}, [], {}, {}

    def entry(c):
        return c.atoms[0].idx if isinstance(c, Ring) else c.idx

    def visit(n, parent):
        if isinstance(n, Ring):
            ring(n, parent, None)
            return
        elems[n.idx] = n.elem
        if parent is not None:
            bonds.append((parent, n.idx, n.head[0]))
        seqs[n.idx] = [entry(c) for c in n.children] + ([] if parent is None else [parent])
        for c in n.children:
            visit(c, n.idx)

    def ring(r, parent, ends):
        ids = [a.idx for a in r.atoms]
        if ends is None:
            path = ids
            if parent is not None:
                bonds.append((parent, ids[0], r.pb))
        else:
            path = [ends[0], *ids, ends[1]] if r.orient == "fwd" else [ends[1], *ids, ends[0]]
        true = path if r.orient == "fwd" else path[::-1]
        nxt = {true[j]: true[(j + 1) % len(true)] for j in range(len(true))}
        prv = {v: u for u, v in nxt.items()}
        edges = [(path[j], path[(j + 1) % len(path)]) for j in range(len(r.bonds))]
        fused_nbr, children = {}, []
        for (u, v), (mark, f) in zip(edges, r.bonds):
            bonds.append((u, v, mark))
            if f is not None:
                s1, s2 = (u, v) if r.orient == "fwd" else (v, u)
                e1, e2 = (s1, s2) if f.orient == "fwd" else (s2, s1)
                fused_nbr[e1], fused_nbr[e2] = f.atoms[0].idx, f.atoms[-1].idx
                children.append((f, (s1, s2)))
        for a in r.atoms:
            elems[a.idx] = a.elem
            labels[a.idx] = a.label
            from_parent = [parent] if ends is None and parent is not None and a is r.atoms[0] else []
            seqs[a.idx] = ([entry(c) for c in a.children] + from_parent + [prv[a.idx], nxt[a.idx]]
                           + ([fused_nbr[a.idx]] if a.idx in fused_nbr else []))
            for c in a.children:
                visit(c, a.idx)
        for f, fends in children:
            ring(f, None, fends)

    visit(root, None)
    return elems, bonds, seqs, labels


def ez_ref(seq, partner, rank):
    """As mol_to_tree.ez_ref, on a precomputed neighbour sequence."""
    if len(seq) == 2:
        return next(x for x in seq if x != partner)
    return seq[(seq.index(partner) + rank) % 3]


def ez_carrier(mol, bond):
    """The end of a stereo double bond that carries E/Z: outside rings, three neighbours."""
    for a in (bond.GetBeginAtom(), bond.GetEndAtom()):
        if not a.IsInRing() and a.GetDegree() == 3:
            return a.GetIdx()
    return None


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
    if any(a.GetSymbol() not in M.ALLOWED or a.GetFormalCharge() or a.GetIsotope() for a in mol.GetAtoms()):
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
    if any(b.GetStereo() not in UNSET_BOND and ez_carrier(mol, b) is None for b in mol.GetBonds()):
        return None
    return mol


def encode(mol):
    """Rooted node tree for a `prepare`d mol, stereo included."""
    rings = [list(r) for r in mol.GetRingInfo().AtomRings()]
    ring_edges = [{frozenset((r[j], r[(j + 1) % len(r)])) for j in range(len(r))} for r in rings]
    ring_of = {a.GetIdx(): [k for k, r in enumerate(rings) if a.GetIdx() in r] for a in mol.GetAtoms()}
    rank = list(Chem.CanonicalRankAtoms(mol, includeChirality=True))
    done = set()

    def mark(i, j):
        b = mol.GetBondBetweenAtoms(i, j)
        return "a" if b.GetIsAromatic() else M.BOND_MARK[M.bond_order(b)]

    def nbrs(i):
        return [b.GetOtherAtomIdx(i) for b in mol.GetAtomWithIdx(i).GetBonds()]

    def child(n, frm):
        return ring_node(n, frm) if ring_of[n] else atom(n, frm)

    def atom(i, parent):
        a = mol.GetAtomWithIdx(i)
        pb = "m" if parent is None else mark(parent, i)
        return Atom(i, a.GetSymbol(), f"{pb}{a.GetDegree()}", [child(n, i) for n in nbrs(i) if n != parent])

    def ring_atom(i, parent):
        kids = [child(n, i) for n in nbrs(i) if n != parent and not mol.GetBondBetweenAtoms(i, n).IsInRing()]
        return RingAtom(i, mol.GetAtomWithIdx(i).GetSymbol(), "", kids)

    def slot(u, v, r):
        others = [s for s, e in enumerate(ring_edges) if s != r and s not in done and frozenset((u, v)) in e]
        return mark(u, v), (fused(others[0], u, v) if others else None)

    def ring_node(a0, parent):
        r = ring_of[a0][0]
        done.add(r)
        cyc, k = rings[r], len(rings[r])
        j = cyc.index(a0)
        fwd, bwd = [cyc[(j + t) % k] for t in range(k)], [cyc[(j - t) % k] for t in range(k)]
        order = fwd if rank[fwd[1]] <= rank[bwd[1]] else bwd
        atoms = [ring_atom(i, parent if i == a0 else None) for i in order]
        bonds = [slot(order[t], order[(t + 1) % k], r) for t in range(k)]
        return Ring("m" if parent is None else mark(parent, a0), "fwd", atoms, bonds)

    def fused(s, s1, s2):
        done.add(s)
        cyc, k = rings[s], len(rings[s])
        j = cyc.index(s1)
        path = [cyc[(j + t) % k] for t in range(k)]
        if path[1] == s2:
            path = [cyc[(j - t) % k] for t in range(k)]
        atoms = [ring_atom(i, None) for i in path[1:-1]]
        return Ring(None, "fwd", atoms, [slot(path[t], path[t + 1], s) for t in range(k - 1)])

    heavy = [a.GetIdx() for a in mol.GetAtoms() if a.GetAtomicNum() > 1]
    outside = [i for i in heavy if not ring_of[i]]
    root = atom(min(outside, key=rank.__getitem__), None) if outside else ring_node(min(heavy, key=rank.__getitem__), None)
    fix_stereo(mol, root)
    return root


def swap_first_two(kids):
    """Flip the parity of a child list."""
    kids[0], kids[1] = kids[1], kids[0]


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
            swap_first_two(nodes[i].children)
            seqs = structure(root)[2]
    for b in mol.GetBonds():
        if b.GetStereo() in UNSET_BOND:
            continue
        u = ez_carrier(mol, b)
        v = b.GetOtherAtomIdx(u)
        su, sv = list(b.GetStereoAtoms())[:: 1 if u == b.GetBeginAtomIdx() else -1]
        want_cis = b.GetStereo() in (Chem.BondStereo.STEREOZ, Chem.BondStereo.STEREOCIS)
        a_, d_ = ez_ref(seqs[u], v, 1), ez_ref(seqs[v], u, 2)
        if ((a_ == su) == (d_ == sv)) != want_cis:
            swap_first_two(nodes[u].children)
            seqs = structure(root)[2]


def to_mol(root):
    """RDKit mol for a node tree, atom i at index i. Every potential stereo element
    the encoding can carry is assigned; unlabelled ring atoms stay unspecified."""
    elems, bonds, seqs, labels = structure(root)
    rw = Chem.RWMol()
    for i in sorted(elems):
        a = Chem.Atom(elems[i])
        a.SetNoImplicit(True)
        rw.AddAtom(a)
    for u, v, mark in bonds:
        rw.AddBond(u, v, BOND_TYPE[mark])
        if mark == "a":
            rw.GetBondBetweenAtoms(u, v).SetIsAromatic(True)
            rw.GetAtomWithIdx(u).SetIsAromatic(True)
            rw.GetAtomWithIdx(v).SetIsAromatic(True)
    m = rw.GetMol()
    Chem.SanitizeMol(m)

    def odd(i):
        return M.is_odd([b.GetOtherAtomIdx(i) for b in m.GetAtomWithIdx(i).GetBonds()], seqs[i])

    for i, label in labels.items():
        if label:
            m.GetAtomWithIdx(i).SetChiralTag(CCW if (label == "ccw") != odd(i) else CW)
    for si in Chem.FindPotentialStereo(m):
        if si.type == Chem.StereoType.Atom_Tetrahedral and si.centeredOn not in labels:
            m.GetAtomWithIdx(si.centeredOn).SetChiralTag(CW if odd(si.centeredOn) else CCW)
        elif si.type == Chem.StereoType.Bond_Double:
            b = m.GetBondWithIdx(si.centeredOn)
            u = ez_carrier(m, b)
            if u is None:
                continue
            v = b.GetOtherAtomIdx(u)
            a_, d_ = ez_ref(seqs[u], v, 1), ez_ref(seqs[v], u, 2)
            b.SetStereoAtoms(*((a_, d_) if u == b.GetBeginAtomIdx() else (d_, a_)))
            b.SetStereo(Chem.BondStereo.STEREOCIS)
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


def acyclic_shapes(mols):
    """mol_to_tree.collect_shapes, restricted to atoms and bonds outside rings."""
    bond_types, sp3_degrees, term_multibond = set(), set(), set()
    for mol in mols:
        for bond in mol.GetBonds():
            a, c = bond.GetBeginAtom(), bond.GetEndAtom()
            if a.IsInRing() or c.IsInRing():
                continue
            order = M.bond_order(bond)
            bond_types.add((min(a.GetDegree(), c.GetDegree()), order, max(a.GetDegree(), c.GetDegree())))
            for end, other in ((a, c), (c, a)):
                if order >= 2 and other.GetDegree() == 1 and end.GetDegree() >= 3:
                    term_multibond.add((order, end.GetDegree(), end.GetSymbol()))
        for atom in mol.GetAtoms():
            if not atom.IsInRing() and all(b.GetBondType() == Chem.BondType.SINGLE for b in atom.GetBonds()):
                sp3_degrees.add(atom.GetDegree())
    return bond_types, sp3_degrees, term_multibond


def ring_heads(trees):
    """(R-node (pb, k) shapes, F-node sizes, ring-atom (n, labelled) shapes) used by the trees."""
    rs, fs, qs = set(), set(), set()

    def walk(n):
        if isinstance(n, Ring):
            if n.pb is not None:
                rs.add((n.pb, len(n.atoms)))
            else:
                fs.add(len(n.atoms) + 2)
            for a in n.atoms:
                walk(a)
            for _, f in n.bonds:
                if f is not None:
                    walk(f)
            return
        if isinstance(n, RingAtom):
            qs.add((len(n.children), bool(n.label)))
        for c in n.children:
            walk(c)

    for t in trees:
        walk(t)
    return rs, fs, qs


def ring_rules(rs, fs, qs):
    """Reflection of every ring, rotation of a root ring, and reordering of a ring
    atom's children (flipping its label if it has one)."""
    out = []
    for pb, k in sorted(rs):
        a, b = [f"?a{i}" for i in range(k)], [f"?b{i}" for i in range(k)]
        listed = " ".join(f"{a[i]} {b[i]}" for i in range(k))
        reflected = " ".join([a[0], *(f"{b[i]} {a[i]}" for i in range(k - 1, 0, -1)), b[0]])
        out.append(f"reflect_{pb}R{k}: ({pb}R{k} fwd {listed}) <=> ({pb}R{k} rev {reflected})")
        if pb == "m":
            rotated = " ".join(f"{a[i % k]} {b[i % k]}" for i in range(1, k + 1))
            out.append(f"rot_mR{k}: (mR{k} ?o {listed}) => (mR{k} ?o {rotated})")
    for k in sorted(fs):
        y, b = [f"?y{i}" for i in range(1, k - 1)], [f"?b{i}" for i in range(k - 1)]
        listed = " ".join([b[0], *(f"{y[i]} {b[i + 1]}" for i in range(k - 2))])
        reflected = " ".join([b[k - 2], *(f"{y[i]} {b[i]}" for i in range(k - 3, -1, -1))])
        out.append(f"reflect_F{k}: (F{k} fwd {listed}) <=> (F{k} rev {reflected})")
    for n, labelled in sorted(qs):
        kids = [f"?c{i}" for i in range(n)]
        for t in range(n - 1):
            swapped = kids[:t] + [kids[t + 1], kids[t]] + kids[t + 2:]
            lhs, rhs = " ".join(kids), " ".join(swapped)
            if labelled:
                out.append(f"comm_q{n}cw_{t}: (q{n}cw ?e {lhs}) => (q{n}ccw ?e {rhs})")
                out.append(f"comm_q{n}ccw_{t}: (q{n}ccw ?e {lhs}) => (q{n}cw ?e {rhs})")
            else:
                out.append(f"comm_q{n}_{t}: (q{n} ?e {lhs}) => (q{n} ?e {rhs})")
    return out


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
    bad = [Chem.MolToSmiles(Chem.RemoveHs(m)) for m, t in zip(mols, trees) if not roundtrip_ok(m, t)]
    if bad:
        raise SystemExit(f"{len(bad)} molecules do not round-trip, e.g. {bad[:3]}")

    bond_types, sp3_degrees, term_multibond = acyclic_shapes(mols)
    lines = [
        "// AUTO-GENERATED by scripts/molecules/ring_mol_to_tree.py -- do not edit by hand.",
        "// Grammar and stereo conventions: see that script's docstring.",
        "//",
        "// Atoms outside rings: re-rooting, rotations and witness-guarded swaps, as",
        "// generated by mol_to_tree.py (they never match a ring or ring-atom node).",
        *(M.reroot_rule(i, o, j) for (i, o, j) in sorted(bond_types)),
        *M.commutativity_rules(sp3_degrees),
        *M.dup_swap_rules(sp3_degrees),
        *M.terminal_multibond_rules(term_multibond),
        "",
        "// Rings: reflection (fwd/rev flip keeps the true orientation, so labels and",
        "// fused-ring attachment are unchanged), rotation of the root ring, and",
        "// reordering of a ring atom's children, flipping its stereo label.",
        *ring_rules(*ring_heads(trees)),
    ]
    os.makedirs(OUTDIR, exist_ok=True)
    with open(os.path.join(OUTDIR, "ring_molecules.json"), "w") as fh:
        json.dump([render(t) for t in trees], fh, indent=2)
        fh.write("\n")
    with open(os.path.join(OUTDIR, "ring_molecules.rewrites"), "w") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"wrote {len(trees)} molecules and {sum(1 for x in lines if ':' in x and not x.startswith('//'))} rules")


if __name__ == "__main__":
    main()
