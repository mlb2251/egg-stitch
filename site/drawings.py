"""SVG pictures of the example programs."""

import math

MOLECULES = {
    "chloroacetic acid": {
        "atoms": [("Cl", 0, 0.5), ("", 0.87, 0), ("", 1.73, 0.5), ("O", 1.73, 1.5), ("OH", 2.6, 0)],
        "bonds": [(0, 1, 1), (1, 2, 1), (2, 3, 2), (2, 4, 1)],
        "groups": [(1, 2, 3)],
    },
    "ADA": {
        "atoms": [
            ("N", 0, 0),
            ("", 0.87, 0.5), ("", 1.73, 0), ("O", 1.73, -1), ("OH", 2.6, 0.5),
            ("", -0.87, 0.5), ("", -1.73, 0), ("O", -1.73, -1), ("HO", -2.6, 0.5),
            ("", 0, -1), ("", 0.3, -1.95), ("O", 1.25, -2.25), ("H2N", -0.5, -2.6),
        ],
        "bonds": [
            (0, 1, 1), (1, 2, 1), (2, 3, 2), (2, 4, 1),
            (0, 5, 1), (5, 6, 1), (6, 7, 2), (6, 8, 1),
            (0, 9, 1), (9, 10, 1), (10, 11, 2), (10, 12, 1),
        ],
        "groups": [(1, 2, 3), (5, 6, 7), (9, 10, 11)],
    },
    "glycylglycine": {
        "atoms": [
            ("H2N", 0, 0.5), ("", 0.87, 0), ("", 1.73, 0.5), ("O", 1.73, 1.5), ("NH", 2.6, 0),
            ("", 3.46, 0.5), ("", 4.33, 0), ("O", 4.33, -1), ("OH", 5.2, 0.5),
        ],
        "bonds": [(0, 1, 1), (1, 2, 1), (2, 3, 2), (2, 4, 1), (4, 5, 1), (5, 6, 1), (6, 7, 2), (6, 8, 1)],
        "groups": [(1, 2, 3), (5, 6, 7)],
    },
}


def molecule_svg(name):
    """Skeletal formula of `name`, with each match of the learned group highlighted."""
    mol = MOLECULES[name]
    pts = [(x * 34, -y * 34) for _, x, y in mol["atoms"]]
    out = []
    for group in mol["groups"]:
        path = " ".join(f"{pts[i][0]:.1f},{pts[i][1]:.1f}" for i in group)
        out.append(f'<polyline class="group" points="{path}"/>')
    for a, b, order in mol["bonds"]:
        (x1, y1), (x2, y2) = pts[a], pts[b]
        length = math.hypot(x2 - x1, y2 - y1)
        nx, ny = (y1 - y2) / length, (x2 - x1) / length
        for off in [0] if order == 1 else [-2, 2]:
            out.append(
                f'<line x1="{x1 + nx * off:.1f}" y1="{y1 + ny * off:.1f}" '
                f'x2="{x2 + nx * off:.1f}" y2="{y2 + ny * off:.1f}"/>'
            )
    for (label, *_), (x, y) in zip(mol["atoms"], pts):
        if label:
            text = {
                "H2N": 'H<tspan class="sub" dy="3">2</tspan><tspan dy="-3">N</tspan>',
                "NH": f'N<tspan x="{x:.1f}" dy="13">H</tspan>',
            }.get(label, label)
            anchor = {"H2N": "end", "HO": "end", "Cl": "end", "OH": "start"}.get(label, "middle")
            dx = {"end": 5, "start": -5, "middle": 0}[anchor]
            out.append(f'<circle class="gap" cx="{x:.1f}" cy="{y:.1f}" r="9"/>')
            out.append(f'<text x="{x + dx:.1f}" y="{y + 5:.1f}" text-anchor="{anchor}">{text}</text>')
    xs, ys = zip(*pts)
    x0, y0 = min(xs) - 30, min(ys) - 16
    w, h = max(xs) + 30 - x0, max(ys) + 16 - y0
    return (
        f'<svg class="molecule" role="img" aria-label="{name}" width="{w:.0f}" '
        f'viewBox="{x0:.1f} {y0:.1f} {w:.1f} {h:.1f}">{"".join(out)}</svg>'
    )


def _number(node):
    """Evaluates an arithmetic term."""
    if isinstance(node, str):
        return math.pi if node == "pi" else float(node)
    op, *args = node
    args = [_number(a) for a in args]
    return {"/": lambda a, b: a / b, "*": lambda a, b: a * b, "tan": math.tan}[op](*args)


def _transform(node):
    """The affine map of `(M scale angle x y)`, as (a, b, c, d, e, f) in SVG's convention."""
    s, t, x, y = map(_number, node[1:])
    return (s * math.cos(t), s * math.sin(t), -s * math.sin(t), s * math.cos(t), x, y)


def _shapes(node):
    """SVG elements for a drawing term."""
    if node == "l":
        return '<line x1="0" y1="0" x2="1" y2="0"/>'
    if node == "c":
        return '<circle r="0.5"/>'
    if node == "r":
        return '<rect x="-0.5" y="-0.5" width="1" height="1"/>'
    op, *args = node
    if op == "C":
        return "".join(map(_shapes, args))
    if op == "T":
        return _group(_shapes(args[0]), _transform(args[1]))
    if op == "repeat":
        out = ""
        for _ in range(int(_number(args[1]))):
            out = _shapes(args[0]) + (_group(out, _transform(args[2])) if out else "")
        return out
    raise ValueError(f"unknown drawing operator {op}")


def _group(body, matrix):
    """Wraps `body` in a transformed SVG group."""
    return f'<g transform="matrix({" ".join(f"{v:.5f}" for v in matrix)})">{body}</g>'


def drawing_svg(node, label):
    """Picture of a drawing term in the nuts-and-bolts language."""
    return f'<svg class="drawing" role="img" aria-label="{label}" viewBox="-5.6 -5.6 11.2 11.2">{_shapes(node)}</svg>'
