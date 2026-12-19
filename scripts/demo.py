"""Optional Windows results walkthrough. Requires Pillow and imageio-ffmpeg."""

from pathlib import Path

import imageio_ffmpeg as ffmpeg
from PIL import Image, ImageDraw, ImageFont

from querylens.reporting import load

data = load(Path("results/10000-uniform"))
mixed = data["results"]["mixed"]
video = ffmpeg.write_frames(
    "docs/QueryLens.mp4", (1280, 720), fps=10, codec="libx264", quality=8
)
video.send(None)


def slide(step, title, subtitle, bars, caption):
    for frame in range(70):
        im = Image.new("RGB", (1280, 720), "#0a1f2a")
        draw = ImageDraw.Draw(im)

        def label(x, y, text, size, colour="white", bold=False, draw=draw):
            font = ImageFont.truetype("segoeuib.ttf" if bold else "segoeui.ttf", size)
            assert draw.textlength(text, font=font) + x < 1270, text
            draw.text((x, y), text, font=font, fill=colour)

        mint = "#62e3be"
        label(
            68,
            48,
            "QUERYLENS     /     SQLITE WORKLOAD STUDY                                      0"
            + str(step)
            + "    /    04",
            24,
            mint,
            True,
        )
        label(64, 120, title, 52, bold=True)
        label(68, 210, subtitle, 28, "#c5d6de")
        scale = max(v for _, v, _ in bars)
        for i, (name, value, unit) in enumerate(bars):
            y = 307 + i * 85
            label(68, y, name, 26)
            width = 580 * value / scale * (1 - (1 - min(frame / 12, 1)) ** 3)
            draw.rectangle(
                (360, y + 9, 361 + width, y + 30), fill=mint if i else "#859fb1"
            )
            label(980, y, f"{value:,.2f} {unit}", 25)
        label(68, 600, caption, 26, mint)
        draw.rectangle(
            (0, 712, 1280 * ((step - 1) * 70 + frame + 1) / 280, 720), fill=mint
        )
        video.send(im.tobytes())


slide(
    1,
    "Which indexes fit the budget?",
    "10,000 uniform orders   /   200,000 bytes available   /   31 timed runs",
    [
        (label, mixed[k]["bytes"], "B")
        for label, k in [
            ("All filters", "naive"),
            ("Single query", "single_query"),
            ("Greedy", "greedy"),
        ]
    ],
    "The customer index fits. The other two strategies exceed the budget.",
)
trials = {tuple(r["indexes"]): r for r in data["trials"]}
slide(
    2,
    "A faster query can cost more",
    "Median time to retrieve one customer’s recent paid orders. Lower is faster.",
    [
        (
            name,
            trials[tuple(mixed[k]["indexes"])]["queries"]["recent"]["median"] / 1000,
            "µs",
        )
        for name, k in [
            ("No index", "none"),
            ("Customer", "greedy"),
            ("Composite", "single_query"),
        ]
    ],
    "The composite wins this query, but requires 262,144 bytes.",
)
slide(
    3,
    "Measure the whole workload",
    "Estimated time per mixed cycle, including insert and update statements.",
    [
        (label, mixed[k]["weighted_ns"] / 1e6, "ms")
        for label, k in [
            ("No index", "none"),
            ("Greedy", "greedy"),
            ("Exhaustive", "exhaustive"),
        ]
    ],
    "Both searches chose orders(customer_id) after testing the storage limit.",
)
slide(
    4,
    "Scale changes the decision",
    "Mixed workload savings under the same storage limit.",
    [
        (
            label,
            load(Path("results") / folder)["results"]["mixed"]["greedy"][
                "improvement_pct"
            ],
            "%",
        )
        for label, folder in [
            ("10k uniform", "10000-uniform"),
            ("10k skewed", "10000-skew"),
            ("100k uniform", "100000-uniform"),
        ]
    ],
    "At 100,000 orders no candidate fits. These warm results are specific to this run.",
)
video.close()
