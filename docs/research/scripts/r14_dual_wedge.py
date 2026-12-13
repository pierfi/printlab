"""R-14: what the A/B dual wedge cancels. Exposure error e(x, y) adds an offset to the tone.

Run: uv run python docs/research/scripts/r14_dual_wedge.py
"""

import numpy as np

N, W = 21, 168.0  # steps, wedge width (mm)
x_a = (np.arange(N) + 0.5) * W / N - W / 2  # patch centres, origin at the wedge centre
x_b = x_a[::-1]  # B runs right-to-left: step i sits at the mirrored position


def report(name: str, err) -> None:
    # rows A (y=0) and B (y=1); broadcast so constant errors become arrays
    ya = np.broadcast_to(err(x_a, 0.0), x_a.shape).astype(float)
    yb = np.broadcast_to(err(x_b, 1.0), x_b.shape).astype(float)
    mean = (ya + yb) / 2
    u = ya - yb
    slope = np.polyfit(x_a - x_b, u, 1)[0]
    print(
        f"{name:28s} max|offset A| {np.max(np.abs(ya)):.4f}  residual after A/B mean: "
        f"spread {np.ptp(mean):.4f}  |U|*W {abs(slope) * W:.4f}  mean(u) {u.mean():+.4f}"
    )


report("linear gradient 0.03/W", lambda x, r: 0.03 * x / W)
report("vertical gradient 0.01/row", lambda x, r: 0.01 * r)
report("vignetting 0.03 at edges", lambda x, r: -0.03 * (2 * x / W) ** 2)
report("linear + vignetting", lambda x, r: 0.03 * x / W - 0.03 * (2 * x / W) ** 2)
