"""组合原语。布局坐标采用 EDA 的 Y 向上坐标，所有接线从实际脚端出发。"""

from itertools import groupby
from math import floor, ceil

from groups import require
from check_net_names import endpoints

INK = "#173F52"
TEAL = "#17665D"
SLATE = "#496476"


def array(items, start, span, minimum, maximum, render, direction=1):
    """相同列/行使用一致节距。单个实例居中，满页不压缩到最小间距以下。"""
    count = len(items)
    if not count:
        return
    pitch = min(maximum, span // max(1, count - 1))
    require(span >= 0 and (count == 1 or pitch >= minimum), "同构阵列超出可用空间，需拆页")
    offset = (span - pitch * (count - 1)) // 2
    centers = [10 * round((start + direction * (offset + pitch * i)) / 10) for i in range(count)]
    require(all(abs(a - b) >= minimum for a, b in zip(centers, centers[1:])), "阵列格点间距不足")
    for item, center in zip(items, centers):
        render(item, center)


def transform(x, y, rotation, mirror):
    if mirror:
        x = -x
    return {0: (x, y), 90: (-y, x), 180: (-x, -y), 270: (y, -x)}[rotation]


def attributes(role, at, body, rotation):
    """Shared baselines for the actual editor, collision checks and the SVG preview."""
    l, b, r, t = body
    x, y = at
    if rotation in (90, 270):
        return [[ceil(r) + 4, y + 2], [ceil(r) + 4, y - 9]]
    if role == "ic":
        return [[l + 4, t + 15], [l + 4, t + 4]]
    return [[floor(l), ceil(t) + 2], [floor(l), floor(b) - 10]]


class Scene:
    def __init__(self, spec, library):
        import guard
        guard.require_inputs(spec, library, "preview", "build", "verify", "sheet-check")
        self.spec, self.library = spec, library
        self.nets = endpoints(spec)
        self.gnd = spec["ground"]
        self.power = set(spec["power"])
        self.rails = set(self.power)
        self.wires = []
        self.parts = {}
        self.flags = []
        self.labels = []
        self.notes = []
        self.frames = {}
        self.levels = spec.get("widths", {}).get("levels", {})
        self.panel = None

    def frame(self, name, box, title):
        self.panel = name
        self.frames[name] = box
        self.note(box[0] + 14, box[3] - 10, f"{len(self.frames) - int('heading' in self.frames):02}    {title}", 12, INK)

    def note(self, x, y, text, h=9, color=TEAL):
        self.notes.append([x, y, text, h, color])
        return [x - 2, y - 2, x + 2, y + 2]

    def place(self, r, x, y, rotation=0, mirror=False):
        require(r not in self.parts, "重复摆放 " + r)
        item = self.spec["parts"][r]
        m = self.library[item["library"]]
        g = m["geometry"]

        def absolute(a, b):
            dx, dy = transform(a, b, rotation, mirror)
            return [x + dx, y + dy]

        pins = {p["pinNumber"]: absolute(p["x"], p["y"]) for p in g["pins"]}
        # Library bodyBBox is in screen coordinates. Pin coordinates already use Y up.
        b = g["bodyBBox"]
        corners = [absolute(b[i + "X"], -b[j + "Y"]) for i in ("min", "max") for j in ("min", "max")]
        body = [f(p[k] for p in corners) for f in (min, max) for k in (0, 1)]
        from topology import layout_role
        role = item["kind"] if self.spec.get("layout") == "columns-v1" else layout_role(item, m)
        self.parts[r] = dict(
            ref=r,
            role=role,
            value=item["value"],
            device=m["device"],
            geometry=g,
            attrs=attributes(role, [x, y], body, rotation),
            pins=pins,
            at=[x, y],
            rotation=rotation,
            mirror=mirror,
            body=body,
            panel=self.panel,
        )
        return pins

    def pair(self, r, n, x, y, vertical=False):
        """按入口网确定姿态，补偿 LED 等符号原点与引脚轴线的偏差。"""
        item = self.spec["parts"][r]
        pins = self.library[item["library"]]["geometry"]["pins"]
        a, b = sorted(pins, key=lambda p: self.nets[r + "." + p["pinNumber"]] != n)
        require(
            self.nets[r + "." + a["pinNumber"]] == n and a["y"] == b["y"] and a["x"] != b["x"],
            "两脚器件轴线不符 " + r,
        )
        rotation = 270 if vertical else 0
        mirror = a["x"] > b["x"]
        if vertical and mirror:
            rotation, mirror = 90, False
        dx, dy = transform((a["x"] + b["x"]) / 2, a["y"], rotation, mirror)
        pts = self.place(r, x - dx, y - dy, rotation, mirror)
        return pts[a["pinNumber"]], pts[b["pinNumber"]]

    def wire(self, n, *pts, role=None, label=None):
        role = role or ("ground" if n == self.gnd else "power" if n in self.rails else "signal")
        self.wires.append(
            dict(
                net=n,
                line=[v for p in pts for v in p],
                width=self.levels.get(role),
                role=role,
                panel=self.panel,
            )
        )
        if label is not None:
            self.labels.append([n, *label])

    def flag(self, n, x, y):
        self.flags.append(["Ground" if n == self.gnd else "Power", n, x, y])

    def series(self, items, nets, x, y, pitch=95):
        require(items and len(items) + 1 == len(nets), "串联端口数不符")
        first = last = None
        for i, r in enumerate(items):
            a, b = self.pair(r, nets[i], x + pitch * i, y)
            if i:
                self.wire(nets[i], last, a, label=[last[0] + 3, y])
            else:
                first = a
            last = b
        return first, last

    def rail(self, items, y, upper, lower, role="power", common_ground=True, feed=0):
        """上端按连续同网分段，下端共轨，不短接独立输出。"""
        for rail, cols in groupby(items, key=lambda a: a[1]):
            xs = []
            for r, n, x in cols:
                a, b = self.pair(r, n, x, y, True)
                self.wire(n, [x, upper], a, role=role)
                self.wire(self.gnd, b, [x, lower])
                xs.append(x)
            if len(xs) > 1:
                self.wire(rail, *[[x, upper] for x in xs], role=role)
            edge = xs[0] if feed < 0 else xs[-1]
            if feed:
                self.wire(rail, [edge, upper], [edge + feed, upper], role=role)
            self.flag(rail, edge + feed, upper)
        xs = [x for r, n, x in items]
        if common_ground and len(xs) > 1:
            self.wire(self.gnd, *[[x, lower] for x in xs])
        for x in xs[:1] if common_ground else xs:
            self.flag(self.gnd, x, lower)

    def divider(self, resistors, output, sense, x, y, left):
        top, mid = self.pair(resistors[0], output, x, y - 30, True)
        low, end = self.pair(resistors[1], sense, x, y - 80, True)
        tap = [x, y - 55]
        self.wire(output, [x, y], top, role="sense")
        self.wire(sense, mid, tap, low, role="sense")
        self.wire(sense, tap, left, role="sense", label=left)
        self.wire(self.gnd, end, [x, y - 105])
        self.flag(self.gnd, x, y - 105)

    def fanout(self, r, x, y):
        pins = self.place(r, x, y)
        supplies = []
        item = self.parts[r]
        vertical = {"top": [], "bottom": []}
        for pin in item["geometry"]["pins"]:
            number = pin["pinNumber"]
            pt = pins[number]
            if r + "." + number not in self.nets:
                continue
            n = self.nets[r + "." + number]
            a, b = pt
            side = pin.get("side", "right" if a > x else "left")
            if side in vertical:
                vertical[side].append((a, b, n, number))
                continue
            require(side in ("left", "right"), "缺芯片脚引出方向 " + r + "." + number)
            sign = 1 if side == "right" else -1
            if n in self.power or n == self.gnd:
                supplies.append((sign, n, b, a))
                continue
            span = 76 if self.spec.get("layout") == "columns-v1" else 48
            end = [a + sign * span, b]
            self.wire(
                n,
                pt,
                end,
                role=self.pin_roles.get(r + "." + number),
                label=[min(a, end[0]) + (0 if sign < 0 else 5), b],
            )
        # Route outer pins first so a horizontal label never crosses the next stub.
        for side, entries in vertical.items():
            if not entries:
                continue
            top = side == "top"
            edge = (max if top else min)(b for _, b, _, _ in entries)
            outside = max(a for a, _, _, _ in entries)
            for i, (a, b, n, number) in enumerate(sorted(entries, reverse=True)):
                lane = edge + (1 if top else -1) * (12 + i * 12)
                if len(entries) == 1 and n == self.gnd and top:
                    self.wire(n, [a, b], [a, lane], [a + 65, lane])
                    self.flag(n, a + 65, lane)
                else:
                    self.wire(n, [a, b], [a, lane], [outside + 80, lane],
                              role=self.pin_roles.get(r + "." + number), label=[outside + 5, lane])
            if top and (len(entries) > 1 or entries[0][2] != self.gnd):
                item["attrs"] = [[item["body"][0], lane + 23], [item["body"][0], lane + 12]]
        # Adjacent supply pins share a vertical local rail. Stagger nearby flags.
        last = {}
        for (sign, n), items in groupby(
            sorted(supplies, key=lambda i: (i[0], -i[2])), key=lambda i: i[:2]
        ):
            batches = []
            for _, _, b, a in sorted(items):
                if not batches or b - batches[-1][-1][1] > 10:
                    batches.append([])
                batches[-1].append([a, b])
            for batch in batches:
                # An upward power glyph occupies 20 units above its tap. A
                # neighbouring ground rail extends past it. Use a named stub
                # with the original power width rather than intersecting ink.
                if (self.spec.get("layout") != "columns-v1" and n != self.gnd
                        and any(side == sign and net == self.gnd
                                and 0 < z - batch[-1][1] <= 20 + (self.levels.get("ground") or 1) / 2
                                for side, net, z, _ in supplies)):
                    for a, b in batch:
                        end = a + sign * 48
                        self.wire(n, [a, b], [end, b], label=[min(a, end) + 3, b])
                    continue
                outer = n == self.gnd or any(abs(batch[0][1] - z) < 26 for z in last.get(sign, []))
                lane = batch[0][0] + sign * (132 if outer else 99)
                if not outer:
                    last.setdefault(sign, []).append(batch[-1][1])
                for pt in batch:
                    self.wire(n, pt, [lane, pt[1]])
                if len(batch) > 1:
                    self.wire(n, [lane, batch[0][1]], [lane, batch[-1][1]])
                self.flag(n, lane, batch[0 if n == self.gnd else -1][1])

    def connector(self, r, x, y):
        geom = self.library[self.spec["parts"][r]["library"]]["geometry"]
        sides = {p["side"] for p in geom["pins"]}
        require(sides in ({"left"}, {"right"}), "仅支持单侧引出连接器")
        pins = self.place(r, x, y, mirror=sides == {"left"})
        for num, (a, b) in pins.items():
            n = self.nets[r + "." + num]
            if n in self.power or n == self.gnd:
                end = a + (30 if b > y else 62)
                self.wire(n, [a, b], [end, b])
                self.flag(n, end, b)
            else:
                self.wire(n, [a, b], [a + 62, b], label=[a + 3, b])
