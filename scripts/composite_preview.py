"""A4 组合预演。按计划绘制，不把矢量示意当成实际回读。"""

from html import escape


def svg(p):
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1170 825" width="2340" height="1650">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<g font-family="Arial, sans-serif">',
    ]

    def text(x, y, s, h=8, c="#163D51"):
        out.append(f'<text x="{x}" y="{825 - y}" font-size="{h}" fill="{c}">{escape(s)}</text>')

    def path(d, color="#963C30", w=1):
        out.append(f'<path d="{d}" stroke="{color}" stroke-width="{w}" fill="none"/>')

    a = p["appearance"]
    legend = p["legend"]
    for l, b, r, t in list(a["frames"].values()) + ([legend["box"]] if legend else []):
        path(f"M{l} {825 - t}h{r - l}v{t - b}H{l}Z", "#397584")
    for x, y, label, h, c in a["labels"]:
        text(x, y - h, label, h, c)
    for w in p["wires"]:
        line = w["line"]
        path(
            "M" + " ".join(f"{x},{825 - y}" for x, y in zip(line[::2], line[1::2])),
            "#246D4F",
            w["width"] or 1,
        )
    for n, x, y in a["names"]:
        text(x, y + 1, n, 7, "#264C95")
    for kind, n, x, y in p["flags"]:
        if kind == "Ground":
            path(f"M{x},{825 - y}v10m-10,0h20m-16,4h12m-9,4h6")
        else:
            path(f"M{x},{825 - y}v-10m-6,0h12")
            text(x - len(n) * 2, y + 13, n, 7)
    for port in p.get("ports", []):
        x, y = port["at"]
        sign = -1 if port["direction"] == "IN" else 1
        path(f"M{x},{825-y}h{10*sign}l{6*sign},-5h{19*sign}l{5*sign},5l{-5*sign},5h{-19*sign}Z", "#17665D")
    for part in p["parts"]:
        l, b, r, t = part["body"]
        x, y = part["at"]
        role = part["role"]
        if role == "testpoint":
            (u, v), = part["pins"].values()
            path(f"M{u},{825 - v}H{l} M{l},{825 - v}a2,2 0 1,0 4,0a2,2 0 1,0 -4,0")
        elif role == "switch":
            (u, v), (w, _) = sorted(part["pins"].values())
            path(f"M{u},{825 - v}H{x-12}l23,-7 M{x+12},{825-v}H{w}")
        elif role in ("ic", "connector", "crystal"):
            path(f"M{l},{825 - t}H{r}V{825 - b}H{l}Z")
            for pin in part["geometry"]["pins"]:
                num = pin["pinNumber"]
                u, v = part["pins"][num]
                side = 1 if u > x else -1
                if pin.get("side") in ("top", "bottom"):
                    path(f"M{u},{825 - v}V{825 - (t if v > y else b)}")
                    continue
                path(f"M{u},{825 - v}H{r if side == 1 else l}")
                label = num + "  " + pin["pinName"] if role == "ic" else num
                text(l + 3 if side < 0 else r - 4 - len(label) * 4.6, v - 2, label, 7)
        else:
            (a1, b1), (a2, b2) = part["pins"].values()
            if role == "capacitor" and b1 == b2:
                path(
                    f"M{min(a1, a2)},{825 - y}H{x - 3}m0,-8v16 M{max(a1, a2)},{825 - y}H{x + 3}m0,-8v16"
                )
            elif role == "capacitor":
                path(
                    f"M{x},{825 - b1}V{825 - y - 3 * (1 if b1 > y else -1)}m-8,0h16 M{x},{825 - b2}V{825 - y - 3 * (1 if b2 > y else -1)}m-8,0h16"
                )
            elif role == "inductor":
                path(f"M{min(a1, a2)},{825 - y}" + f"q{abs(a1 - a2) / 8},-10 {abs(a1 - a2) / 4},0 " * 4)
            elif role == "led":
                path(f"M{a1},{825 - b1}H{x - 6}v-7l12,7l-12,7z M{x + 6},{825 - b1 - 7}v14m0,-7H{a2}")
            else:
                path(f"M{l},{825 - t}H{r}V{825 - b}H{l}Z")
                for u, v in [(a1, b1), (a2, b2)]:
                    path(f"M{u},{825 - v}L{max(l, min(r, u))},{825 - max(b, min(t, v))}")
        for pos, s in zip(part["attrs"], (part["ref"], part["value"])):
            text(*pos, s)
    for part in p["parts"]:
        for number in part.get("noConnect", []):
            x, y = part["pins"][number]
            path(f"M{x-3},{822-y}l6,6m0,-6l-6,6", "#306CA3")
    if legend:
        for x, y, w, h in legend["bars"]:
            path(f"M{x} {825 - y + h / 2}h{w}", "#17665D", h + 1)
        for x, y, s, h in legend["texts"]:
            text(x, y - h, s, h)
    if not legend:
        text(40, 110, "缺少完整分段线宽，仅可预览", 12, "#A73827")
    text(620, 120, p["topology"]["project"], 16)
    text(620, 90, "布局预演   /   符号与实际间距以客户端回读为准", 11)
    return "\n".join(out + ["</g></svg>"])
