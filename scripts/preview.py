"""Vector preview of the indicator template. Electrical evidence comes from readback."""

from html import escape


def svg(plan):
    if plan.get("schema") == 5:
        height = 845 * len(plan["pages"])
        rows = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1170 {height}" width="2340" height="{height*2}">',
                '<rect width="100%" height="100%" fill="#dce6eb"/>']
        for i, page in enumerate(plan["pages"]):
            rows.append(svg(page).replace('width="2340" height="1650"',
                                           f'y="{845*i}" width="1170" height="825"', 1))
        return "\n".join(rows + ["</svg>"])
    if plan.get("schema")==4:
        from composite_preview import svg as render
        return render(plan)
    appearance = plan.get("appearance")
    floor = (
        min(appearance["frame"][1], plan["legend"]["box"][1] if plan.get("legend") else 810)
        if appearance
        else 500
    )
    height = 842 - floor
    rows = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="120 0 1010 {height}" width="2020" height="{height * 2}">',
        '<rect x="120" width="1010" height="100%" fill="white"/>',
        '<g font-family="Arial, PingFang SC, sans-serif" fill="#173F52">',
    ]

    def text(x, y, value, h=8, color="#173F52", bold=False):
        weight = 700 if bold else 400
        rows.append(
            f'<text x="{x}" y="{810 - y}" font-size="{h}" font-weight="{weight}" fill="{color}">{escape(value)}</text>'
        )

    def path(d, color="#943C28", w=1.3):
        rows.append(f'<path d="{d}" stroke="{color}" stroke-width="{w}" fill="none"/>')

    if appearance:
        l, b, r, t = appearance["frame"]
        rows.append(
            f'<rect x="{l}" y="{810 - t}" width="{r - l}" height="{t - b}" fill="none" stroke="#397584" stroke-dasharray="6 4"/>'
        )
        for x, y, label, h, col in appearance["labels"]:
            text(x, y - h * 0.86, label, h, col, True)
    for wire in plan["wires"]:
        line = wire["line"]
        points = " ".join(f"{x},{810 - y}" for x, y in zip(line[::2], line[1::2]))
        rows.append(
            f'<polyline points="{points}" stroke="#17665D" stroke-width="{wire.get("width") or 1}" fill="none"/>'
        )
    for kind, name, x, y in plan["flags"]:
        v = 810 - y
        if kind == "Power":
            path(f"M{x},{v}v-10m-7,0h14")
            text(x - 8, y + 14, name)
        else:
            path(f"M{x},{v}v10m-10,0h20m-16,4h12m-9,4h6")
    for c in plan.get("channels", []):
        y = c["y"]
        text(495, y + 4, c["mid"])
        for x in (390, 610):
            rows.append(f'<circle cx="{x}" cy="{810 - y}" r="2.5" fill="#17665D"/>')
    for part in plan["parts"]:
        role = part["role"]
        x, y = part["at"]
        a, b = part["pins"]["1"], part["pins"]["2"]
        u, v = 810 - a[1], 810 - b[1]
        if role == "connector":
            path(f"M{x - 20},{u - 10}h30v30h-30z M{x + 10},{u}H{a[0]} M{x + 10},{v}H{b[0]}")
            text(x + 3, a[1] - 2, "1", 7)
            text(x + 3, b[1] - 2, "2", 7)
            p, q = x - 20, x - 20
            top, low = y + 20, y - 26
        elif role == "capacitor":
            path(f"M{x},{u}V{810 - y - 3}m-9,0h18m-18,6h18m-9,0V{v}")
            p, q = x + 15, x + 15
            top, low = y + 1, y - 10
        else:
            if role == "resistor":
                path(f"M{a[0]},{u}H{x - 10}v-4h20v8h-20v-4 M{x + 10},{u}H{b[0]}")
            else:
                path(
                    f"M{a[0]},{u}H{x - 6}v-7l12,7l-12,7v-7 M{x + 6},{u - 7}v14m0,-7H{b[0]} M{x - 3},{u - 10}l8,-8h-4m4,0v4 M{x + 3},{u - 8}l8,-8h-4m4,0v4"
                )
            p, q = x - 8, x - 8
            top, low = a[1] + (9 if role == "resistor" else 22), a[1] - 15
        text(p, top, part["ref"], 8, "#173F52", True)
        text(q, low, part["value"])
    legend = plan.get("legend")
    if legend:
        l, b, r, t = legend["box"]
        rows.append(
            f'<rect x="{l}" y="{810 - t}" width="{r - l}" height="{t - b}" fill="none" stroke="#397584" stroke-dasharray="6 4"/>'
        )
        for x, y, w, h in legend["bars"]:
            rows.append(
                f'<rect x="{x}" y="{810 - y}" width="{w}" height="{h}" fill="#17665D" stroke="#17665D"/>'
            )
        for x, y, s, h in legend["texts"]:
            text(x, y - h * 0.86, s, h, "#17665D", h >= 12)
    else:
        text(685, 755, "缺少完整线宽计划，仅可预览", 12, "#A73827", True)
    text(140, floor - 18, "拓扑预览 · 文字、符号和网络以客户端回读为准", 8, "#516273")
    return "\n".join(rows + ["</g></svg>"])
