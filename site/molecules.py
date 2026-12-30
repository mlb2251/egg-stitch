"""Skeletal formulas of the example molecules."""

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
    x0, y0 = min(xs) - 23, min(ys) - 16
    w, h = max(xs) + 23 - x0, max(ys) + 16 - y0
    return (
        f'<svg class="molecule" role="img" aria-label="{name}" width="{w:.0f}" '
        f'viewBox="{x0:.1f} {y0:.1f} {w:.1f} {h:.1f}">{"".join(out)}</svg>'
    )

