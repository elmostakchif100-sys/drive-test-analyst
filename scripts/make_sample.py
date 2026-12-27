#!/usr/bin/env python3
"""Writes examples/sample_drive.csv: an invented drive on an invented network (MCC 001, MNC 01, the test network). No real place or cell."""
import csv, math, os, random

random.seed(7)
H = ["time", "tech", "pci", "arfcn", "rsrp", "rsrq", "sinr", "event", "mcc", "mnc", "neighbors", "bler", "lte_dl_phy_mbps", "dl_mbps", "ul_mbps", "ping_ms", "sinr_susp"]
cells = {10: 60, 13: 200, 21: 330}                      # PCI -> second at which the phone is nearest; 10 and 13 share PCI mod 3
rows, cur = [], 10
clock = lambda s: f"2026-01-15 10:{s // 60:02d}:{s % 60:02d}"
rows.append(dict(time=clock(0), event="Internet probe on"))
force = {150: 13, 154: 10, 170: 13, 262: 21}
for s in range(1, 420, 2):
    lv = {p: -72 - 0.17 * abs(s - c) + random.uniform(-2, 2) for p, c in cells.items()}
    for k, p in force.items():
        if s - 1 <= k <= s and p != cur:
            rows.append(dict(time=clock(k), event=f"Cell change: [LTE pci={cur} arfcn=1850] -> [LTE pci={p} arfcn=1850]"))
            cur = p
    nb = "|".join(f"{p}:1850:{lv[p]:.0f}" for p in sorted(lv, key=lv.get, reverse=True) if lv[p] > lv[cur] - 18 or p == cur)
    gap = lv[cur] - max(v for p, v in lv.items() if p != cur)
    busy = 90 <= s <= 130
    rows.append(dict(time=clock(s), tech="LTE", pci=cur, arfcn=1850, rsrp=round(lv[cur]), rsrq=round(-9 - max(0, 6 - gap) / 3), sinr=round(max(-3, min(24, 6 + gap * 0.7))),
                     mcc="001", mnc="01", neighbors=nb, bler=round(random.uniform(6, 11) if busy else random.uniform(0, 30), 1), lte_dl_phy_mbps=round(random.uniform(20, 60) if busy else 0.02, 2), sinr_susp=0))
    if 40 <= s <= 180 or 300 <= s <= 380:
        rows.append(dict(time=clock(s), tech="NR", pci=501, rsrp=round(-88 - 0.12 * abs(s - 110) + random.uniform(-2, 2)) if s <= 180 else round(-104 + random.uniform(-3, 3)), sinr=11))
rows.append(dict(time=clock(131), tech="LTE", pci=10, arfcn=1850, event="Speed test", dl_mbps=48.2, ul_mbps=11.6, ping_ms=41))
rows.append(dict(time=clock(296), event="Internet back · 24 s without an answer"))
rows.sort(key=lambda r: r["time"])
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "sample_drive.csv")
with open(out, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, H, restval="")
    w.writeheader()
    w.writerows(rows)
