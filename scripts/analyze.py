#!/usr/bin/env python3
"""Drive-test analyst: reads a phone drive-test CSV (and optionally its RRC capture) and writes an
English + Arabic report. Standard library only; tshark is needed only for the capture.

  python3 -I analyze.py drive.csv [--pcap drive_rrc.pcap] [--out DIR] [--map rsrp=RSRP_dBm ...]

Nothing is sent anywhere. Subscriber identities, positions and site names are never written.
"""
import argparse, csv, html, json, math, os, re, shutil, statistics as st, subprocess, sys
from collections import Counter
from datetime import datetime, timezone, timedelta

VERSION = "0.1.0"
# Working limits. They are choices, not standards; every one can be changed on the command line.
LIM = dict(rsrp=-100.0, rsrp_share=90.0, sinr=5.0, sinr_share=90.0, ho_min=6.0, pp_share=10.0, pp_s=10.0,
           pci_db=6.0, bler_mbps=1.0, bler_n=5, min_n=20, cut_s=10)
ALIAS = {
    "time": ["time", "timestamp", "datetime"], "tech": ["tech", "rat", "networktech"], "pci": ["pci", "physcellid"],
    "arfcn": ["arfcn", "earfcn", "dl_earfcn"], "rsrp": ["rsrp", "rsrp_dbm", "level"], "rsrq": ["rsrq", "rsrq_db", "qual"],
    "sinr": ["sinr", "rssnr", "snr"], "event": ["event"], "neighbors": ["neighbors"], "mcc": ["mcc"], "mnc": ["mnc"],
    "bler": ["bler"], "phy": ["lte_dl_phy_mbps"], "rx": ["rx_mbps"], "dl": ["dl_mbps"], "ul": ["ul_mbps"], "ping": ["ping_ms"],
    "susp": ["sinr_susp"], "held": ["sinr_held"], "speed": ["speed_mps"], "ecno": ["ecno"]}
OFF = "Mobile data is switched off"


def num(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def when(s):
    s = (s or "").strip()
    for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S.%f", "%Y.%m.%d_%H.%M.%S", "%d/%m/%Y %H:%M:%S"):
        try:
            return datetime.strptime(s, f).replace(tzinfo=timezone.utc).timestamp()   # wall clock, zone solved later
        except ValueError:
            pass
    return None


def hms(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%H:%M:%S")


def load(path, maps):
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
        rd = csv.DictReader(f)
        heads = {h.strip().lower(): h for h in (rd.fieldnames or []) if h}
        col = {}
        for k, names in ALIAS.items():
            if k in maps:
                if maps[k].strip().lower() not in heads:
                    raise SystemExit(f"--map {k}: no column named {maps[k]!r}")
                col[k] = heads[maps[k].strip().lower()]
            else:
                col[k] = next((heads[n] for n in names if n in heads), None)
        missing = [k for k in ("time", "rsrp") if not col[k]]
        if missing:
            raise SystemExit("columns not found: " + ", ".join(missing) + ". Columns in the file: " + ", ".join(list(heads)[:60]) + ". Use --map name=COLUMN")
        rows, bad = [], 0
        for r in rd:
            t = when(r.get(col["time"]))
            if t is None:
                bad += 1
                continue
            rows.append({"t": t, **{k: ((r.get(c) or "").strip() if c else "") for k, c in col.items() if k != "time"}})
    return rows, bad, col


def tech_of(r, has):
    x = r["tech"].upper()
    if not has:
        return "LTE" if r["rsrp"] else ""
    if x in ("LTE", "4G", "LTE-A", "LTE+"):
        return "LTE"
    if x.startswith(("NR", "5G")):
        return "NR"
    return x


CELL = re.compile(r"Cell change: \[(.*?)\] -> \[(.*?)\]")
LTE = re.compile(r"LTE pci=(\d+) arfcn=(\d+)")


def cell_changes(rows, lte):
    """(t, (pci, arfcn) from, to). Event lines are used when the file has them: a cell held for one second may have no reading."""
    ev = [(r["t"], CELL.search(r["event"])) for r in rows if r["event"]]
    ev = [(t, m) for t, m in ev if m]
    out = []
    if ev:
        for t, m in ev:
            a, b = LTE.search(m.group(1)), LTE.search(m.group(2))
            if a and b and a.groups() != b.groups():
                out.append((t, tuple(map(int, a.groups())), tuple(map(int, b.groups()))))
        return out, "events"
    prev = None
    for r in lte:
        p, a = num(r["pci"]), num(r["arfcn"])
        if p is None:
            continue
        c = (int(p), int(a) if a is not None else -1)
        if prev and c != prev[1] and r["t"] - prev[0] <= 30:
            out.append((r["t"], prev[1], c))
        prev = (r["t"], c)
    return out, "readings"


def pingpongs(ch, win):
    return [(b[0], a[1], a[2]) for a, b in zip(ch, ch[1:]) if a[1] == b[2] and a[2] == b[1] and b[0] - a[0] <= win]


def pci_conflicts(lte, db):
    """Neighbours on the serving carrier within [db] of the serving cell, or stronger, that share PCI, PCI mod 6 or PCI mod 3."""
    c, seen, both = {}, 0, 0
    for r in lte:
        p, a, lv = num(r["pci"]), num(r["arfcn"]), num(r["rsrp"])
        if not r["neighbors"] or None in (p, a, lv):
            continue
        n = []
        for one in r["neighbors"].split("|"):
            q = one.split(":")
            if len(q) == 3 and all(num(x) is not None for x in q):
                n.append((int(float(q[0])), int(float(q[1])), float(q[2])))
        nb = [x for x in n if x[1] == int(a) and x[0] != int(p) and -140 <= x[2] <= -43]
        seen += 1
        both += bool(nb)
        for q, _, l in nb:
            if l >= lv - db and q % 3 == int(p) % 3:
                k = (min(int(p), q), max(int(p), q), int(a))
                d = c.setdefault(k, {"n": 0, "mod6": q % 6 == int(p) % 6, "best": -99.0})
                d["n"] += 1
                d["best"] = max(d["best"], l - lv)
    return c, seen, both


# ---------------------------------------------------------------- capture
FIELDS = ["frame.time_epoch", "gsmtap.uplink", "_ws.col.info", "lte-rrc.targetPhysCellId", "e212.mcc", "e212.mnc", "lte-rrc.nr_Config_r15",
          "e212.tai.mcc", "e212.tai.mnc", "e212.gummei.mcc", "e212.gummei.mnc"]


def read_pcap(path):
    if not shutil.which("tshark"):
        return None, "tshark is not installed"
    try:                                               # names differ between versions: an unknown one would stop tshark
        known = subprocess.run(["tshark", "-G", "fields"], capture_output=True, text=True, timeout=120, errors="replace").stdout
    except (OSError, subprocess.SubprocessError) as e:
        return None, f"tshark failed: {type(e).__name__}"
    names = {x.split("\t")[2] for x in known.splitlines() if x.startswith("F\t") and x.count("\t") > 2}
    use = [f if f in names or f.startswith("_ws.") else None for f in FIELDS]
    if "lte-rrc.targetPhysCellId" not in names:
        return None, "this tshark does not decode LTE RRC"
    cmd = ["tshark", "-r", path, "-T", "fields", "-E", "separator=/t", "-E", "occurrence=f"]
    for f in use:
        if f:
            cmd += ["-e", f]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=600, errors="replace")
    except (OSError, subprocess.SubprocessError) as e:
        return None, f"tshark failed: {type(e).__name__}"
    out = []
    for line in p.stdout.splitlines():
        it = iter(line.split("\t"))
        q = [next(it, "") if f else "" for f in use]
        t = num(q[0])
        if t is None:
            continue
        out.append(dict(t=t, up=q[1] in ("1", "True"), info=q[2], target=int(q[3]) if q[3].isdigit() else None,
                        plmn=next(((int(a), int(b)) for a, b in ((q[7], q[8]), (q[9], q[10]), (q[4], q[5])) if a.isdigit() and b.isdigit()), None),
                        nr={"0": "release", "1": "setup"}.get(q[6])))
    if not out:
        return None, "tshark read no message from the capture"
    return sorted(out, key=lambda m: m["t"]), None


def zone(msgs, t0, t1):
    """The CSV has the phone's wall clock, the capture has UTC. The offset with the largest overlap, in steps of 15 minutes."""
    a, b = msgs[0]["t"], msgs[-1]["t"]
    best = max(range(-48, 57), key=lambda k: (min(b + k * 900, t1) - max(a + k * 900, t0), -abs(k)))
    if min(b + best * 900, t1) - max(a + best * 900, t0) <= 0:
        return None
    return best * 900


def connections(msgs, own):
    """RRC connections with the operator that answered. Another operator than the recorded one = the phone's other SIM."""
    s = [i for i, m in enumerate(msgs) if m["up"] and m["info"].startswith("RRCConnectionRequest")]
    out = []
    for n, i in enumerate(s):
        end = s[n + 1] if n + 1 < len(s) else len(msgs)
        rel = next((k for k in range(i, end) if not msgs[k]["up"] and "RRCConnectionRelease" in msgs[k]["info"]), None)
        c = dict(t=msgs[i]["t"], released=rel is not None, net=None, imsi_net=None)
        # without a release the end is unknown: 15 s at most are taken as this connection's
        c["end"] = msgs[rel]["t"] if rel is not None else min(msgs[end - 1]["t"], c["t"] + 15)
        for m in msgs[i:end]:
            if m["plmn"] and m["t"] <= c["end"]:
                if not m["up"] and re.search(r"(Tracking area update|Attach) accept", m["info"]):
                    c["net"] = c["net"] or m["plmn"]
                elif m["up"] and "Identity response" in m["info"]:
                    c["imsi_net"] = c["imsi_net"] or m["plmn"]
        out.append(c)
    others = {c["net"] for c in out if c["net"] and own and c["net"] != own}
    for c in out:
        c["other"] = bool(own) and (c["net"] in others if c["net"] else c["imsi_net"] in others and c["imsi_net"] != own)
        c["own"] = bool(own) and not c["other"] and own in (c["net"], c["imsi_net"])
    return out


def capture(msgs, own, changes):
    con = connections(msgs, own)
    oth = [c for c in con if c["other"]]

    def foreign(m):
        return any(c["t"] <= m["t"] <= c["end"] for c in oth)
    cmds = [(m["t"], m["target"]) for m in msgs if m["target"] is not None and not m["up"] and not foreign(m)]
    rels = [m for m in msgs if not m["up"] and "RRCConnectionRelease" in m["info"] and not foreign(m)]
    kinds = []
    used, used_con = set(), set()
    for t, a, b in changes:
        c = next((i for i, (x, p) in enumerate(cmds) if i not in used and p == b[0] and -5 <= x - t <= 2), None)
        if c is not None:
            used.add(c)
            kinds.append("handover")
            continue
        n = next((i for i, x in enumerate(con) if i not in used_con and not x["other"] and -4 <= x["t"] - t <= 1.5), None)
        # idle = the last thing known of this SIM's connection, before the request that may explain the change, is its release
        past = [(x["t"], "request") for x in con if not x["other"] and x["t"] < t - 4] + [(m["t"], "release") for m in rels if m["t"] <= t]
        rel = bool(past) and max(past)[1] == "release"
        ree = any(m["up"] and "ReestablishmentRequest" in m["info"] and -4 <= m["t"] - t <= 1.5 for m in msgs)
        if ree:
            kinds.append("reestablishment")
        elif rel:
            kinds.append("idle reselection")
        elif n is not None and con[n]["own"]:
            used_con.add(n)
            kinds.append("new connection")
        else:
            kinds.append("unknown")
    # 5G: setup and release orders of the network; a new connection of this SIM ends 5G too
    nr, cur = [], None
    marks = sorted([(m["t"], m["nr"]) for m in msgs if m["nr"] and not m["up"]] + [(c["t"], "restart") for c in con if c["own"]] +
                   [(m["t"], "conn release") for m in rels])
    for t, k in marks:
        if k == "setup":
            cur = cur if cur is not None else t
        elif cur is not None:
            nr.append((cur, t, {"release": "5G released by the network", "restart": "new connection opened by the phone",
                                "conn release": "whole connection released by the network"}[k]))
            cur = None
    if cur is not None:
        nr.append((cur, None, "still on at the end of the capture"))
    return dict(connections=len(con), other=[c["t"] for c in oth], commands=len(cmds), kinds=kinds, nr=nr)


# ---------------------------------------------------------------- analysis
def share(v, f):
    return 100.0 * sum(1 for x in v if f(x)) / len(v) if v else None


def analyse(rows, lim, msgs=None, why_no_pcap=None, has_tech=True):
    for r in rows:
        r["k"] = tech_of(r, has_tech)
    lte = [r for r in rows if r["k"] == "LTE" and num(r["rsrp"]) is not None and -140 <= num(r["rsrp"]) <= -43 and not r["dl"]]
    nr = [r for r in rows if r["k"] == "NR" and num(r["rsrp"]) is not None and -156 <= num(r["rsrp"]) <= -31]
    ev = [r for r in rows if r["event"]]
    t0, t1 = min(r["t"] for r in rows), max(r["t"] for r in rows)
    D = dict(start=t0, end=t1, minutes=(t1 - t0) / 60, n4=len(lte), n5=len(nr), pcap=None, pcap_note=why_no_pcap, limits=lim)
    lv = [num(r["rsrp"]) for r in lte]
    if lv:
        s = sorted(lv)
        D["rsrp"] = dict(mean=st.fmean(lv), min=s[0], max=s[-1], p10=s[int(0.1 * (len(s) - 1))], ok=share(lv, lambda x: x >= lim["rsrp"]))
        flagged = [r for r in lte if r["susp"] == "1" or r["held"] == "1"]
        q = [num(r["sinr"]) for r in lte if r not in flagged and num(r["sinr"]) is not None and -30 <= num(r["sinr"]) <= 40] if len(flagged) < len(lte) else []
        D["sinr"] = dict(n=len(q), left_out=len(flagged), mean=st.fmean(q) if q else None, ok=share(q, lambda x: x >= lim["sinr"]))
        rq = [num(r["rsrq"]) for r in lte if num(r["rsrq"]) is not None and -34 <= num(r["rsrq"]) <= 3]
        D["rsrq"] = st.fmean(rq) if rq else None
        w = min(lte, key=lambda r: num(r["rsrp"]))
        D["weakest"] = dict(t=w["t"], pci=w["pci"], rsrp=num(w["rsrp"]))
    D["serving"] = Counter((r["pci"], r["arfcn"]) for r in lte).most_common(6)
    D["tech"] = dict(Counter(r["k"] for r in rows if r["k"]))
    ch, src = cell_changes(rows, lte)
    D["changes"], D["changes_from"] = ch, src
    own = Counter((int(num(r["mcc"])), int(num(r["mnc"]))) for r in lte if num(r["mcc"]) is not None and num(r["mnc"]) is not None)
    own = next(iter(own)) if len(own) == 1 else None
    kinds = None
    if msgs:
        z = zone(msgs, t0, t1)
        if z is None:
            D["pcap_note"] = "the capture and the CSV do not overlap in time"
        else:
            m2 = [dict(m, t=m["t"] + z) for m in msgs]
            m2 = [m for m in m2 if t0 - 60 <= m["t"] <= t1 + 5]
            cover = max(0.0, min(t1, m2[-1]["t"]) - max(t0, m2[0]["t"])) / max(1.0, t1 - t0) if m2 else 0
            D["pcap"] = dict(capture(m2, own, ch), offset_h=z / 3600, cover=100 * cover, messages=len(m2), own_known=own is not None)
            kinds = D["pcap"]["kinds"]
    ho = [c for c, k in zip(ch, kinds) if k == "handover"] if kinds is not None else ch
    D["ho"] = dict(n=len(ho), per_min=len(ho) / D["minutes"] if D["minutes"] > 0.2 else None, proven=kinds is not None)
    # a ping-pong needs two consecutive moves of the counted kind
    if kinds is None:
        D["pp"] = pingpongs(ch, lim["pp_s"])
    else:
        D["pp"] = [x for i, x in enumerate_pp(ch, lim["pp_s"]) if kinds[i] == kinds[i + 1] == "handover"]
    D["conflicts"], D["nb_rows"], D["nb_same"] = pci_conflicts(lte, lim["pci_db"])
    b = [(num(r["bler"]), num(r["phy"])) for r in lte if num(r["bler"]) is not None]
    bl = [x for x, m in b if m is not None and m >= lim["bler_mbps"]]
    D["bler"] = dict(n=len(b), loaded=len(bl), mean=st.fmean(bl) if len(bl) >= lim["bler_n"] else None, any_rate=any(m is not None for _, m in b)) if b else None
    # 5G as the phone showed it
    if nr:
        nl = [num(r["rsrp"]) for r in nr]
        stay, cur = [], [nr[0]]
        for a, c in zip(nr, nr[1:]):
            if c["t"] - a["t"] > 5 and any(a["t"] < r["t"] < c["t"] for r in lte):
                stay.append(cur)
                cur = []
            cur.append(c)
        stay.append(cur)
        D["nr"] = dict(share=100.0 * len({r["t"] for r in nr}) / max(1, len({r["t"] for r in lte} | {r["t"] for r in nr})), mean=st.fmean(nl), min=min(nl), max=max(nl),
                       stays=[(s[0]["t"], s[-1]["t"], num(s[0]["rsrp"]), num(s[-1]["rsrp"])) for s in stay])
    cuts = []
    off = sum(1 for r in ev if OFF in r["event"])
    for r in ev:
        m = re.search(r"(Internet back|Internet still off at the stop|Internet off until)[^\d]*(\d+) s", r["event"])
        if m and int(m.group(2)) >= lim["cut_s"]:
            cuts.append((r["t"], int(m.group(2)), m.group(1) == "Internet still off at the stop"))
    D["cuts"], D["data_off"] = cuts, off
    D["probe"] = any(r["event"].startswith("Internet probe on") for r in ev)
    D["speed"] = [dict(t=r["t"], dl=num(r["dl"]), ul=num(r["ul"]), ping=num(r["ping"])) for r in rows if num(r["dl"]) is not None]
    g3 = [num(r["ecno"]) for r in rows if r["k"] in ("3G", "WCDMA", "UMTS") and num(r["ecno"]) is not None]
    D["g3"] = dict(n=sum(1 for r in rows if r["k"] in ("3G", "WCDMA", "UMTS")), ecno=st.fmean(g3) if g3 else None)
    return D


def enumerate_pp(ch, win):
    for i, (a, b) in enumerate(zip(ch, ch[1:])):
        if a[1] == b[2] and a[2] == b[1] and b[0] - a[0] <= win:
            yield i, (b[0], a[1], a[2])


# ---------------------------------------------------------------- report
KIND_AR = {"handover": "handover بأمر من الشبكة", "new connection": "فتح اتصال جديد من الهاتف", "idle reselection": "إعادة اختيار الخلية في وضع الخمول",
           "reestablishment": "إعادة إنشاء الاتصال", "unknown": "غير معروف من هذا الالتقاط"}
KIND_EN = {"handover": "handover ordered by the network", "new connection": "new connection opened by the phone", "idle reselection": "reselection in idle",
           "reestablishment": "connection re-established", "unknown": "not known from this capture"}
NR_AR = {"5G released by the network": "أمرت الشبكة بحذف 5G", "new connection opened by the phone": "فتح الهاتف اتصالًا جديدًا",
         "whole connection released by the network": "حرّرت الشبكة الاتصال كله", "still on at the end of the capture": "ما زالت تعمل عند نهاية الالتقاط"}


def f(x, d=1, u=""):
    return "-" if x is None else f"{x:.{d}f}{u}"


def report(D, ar):
    T = (lambda e, a: a) if ar else (lambda e, a: e)
    L = D["limits"]
    S = []                                             # sections: (title, [lines], table or None)
    find = []
    few = D["n4"] < L["min_n"]
    if D["n4"]:
        r, q = D["rsrp"], D["sinr"]
        if few:
            find.append(("?", T(f"Only {D['n4']} readings on 4G: too few to judge the network.", f"عدد قراءات 4G هو {D['n4']} فقط: لا يكفي للحكم على الشبكة.")))
        else:
            ok = r["ok"] >= L["rsrp_share"]
            find.append(("+" if ok else "!", T(f"Coverage: {f(r['ok'])}% of the 4G readings are at {L['rsrp']:.0f} dBm or better (target {L['rsrp_share']:.0f}%).",
                                               f"التغطية: {f(r['ok'])}% من قراءات 4G عند {L['rsrp']:.0f} dBm أو أفضل (الهدف {L['rsrp_share']:.0f}%).")))
            if q["n"] >= L["min_n"]:
                ok = q["ok"] >= L["sinr_share"]
                find.append(("+" if ok else "!", T(f"Quality: SINR is {L['sinr']:.0f} dB or better in {f(q['ok'])}% of the readings (target {L['sinr_share']:.0f}%).",
                                                   f"الجودة: SINR عند {L['sinr']:.0f} dB أو أفضل في {f(q['ok'])}% من القراءات (الهدف {L['sinr_share']:.0f}%).")))
            else:
                find.append(("?", T(f"Quality: only {q['n']} usable SINR readings, no verdict.", f"الجودة: عدد قراءات SINR الصالحة هو {q['n']} فقط، دون حكم.")))
        rows = [(T("RSRP: mean / 10th percentile / min / max (dBm)", "RSRP: المتوسط / المئين العاشر / الأدنى / الأقصى (dBm)"), f"{f(r['mean'])} / {f(r['p10'],0)} / {f(r['min'],0)} / {f(r['max'],0)}"),
                (T("RSRQ: mean (dB)", "RSRQ: المتوسط (dB)"), f(D["rsrq"])), (T("SINR: mean (dB), readings used", "SINR: المتوسط (dB)، القراءات المستعملة"), f"{f(q['mean'])}, {q['n']}"),
                (T("Weakest reading", "أضعف قراءة"), f"{hms(D['weakest']['t'])} · PCI {D['weakest']['pci'] or '-'} · {f(D['weakest']['rsrp'],0)} dBm"),
                (T("Most used cells (PCI/EARFCN: readings)", "أكثر الخلايا استعمالًا (PCI/EARFCN: القراءات)"), ", ".join(f"{p or '-'}/{a or '-'}: {n}" for (p, a), n in D["serving"]))]
        note = [T(f"{q['left_out']} SINR readings left out: the recorder marked them as frozen or unreliable.", f"استُبعدت {q['left_out']} قراءة SINR: علّمها التسجيل بأنها جامدة أو غير موثوقة.")] if q["left_out"] else []
        S.append((T("4G coverage and quality", "تغطية 4G وجودتها"), note, rows))
    else:
        find.append(("?", T("No 4G reading in this file: 4G coverage is not judged.", "لا توجد قراءة 4G في هذا الملف: لا حكم على تغطية 4G.")))
    # mobility
    P, H = D["pcap"], D["ho"]
    rows, note = [], []
    rows.append((T("Changes of 4G cell", "تغييرات خلية 4G"), str(len(D["changes"]))))
    if H["proven"]:
        for k, n in Counter(P["kinds"]).most_common():
            rows.append(("- " + T(KIND_EN[k], KIND_AR[k]), str(n)))
        rows.append((T("Handovers per minute", "عمليات handover في الدقيقة"), f(H["per_min"])))
        rows.append((T(f"Ping-pong handovers (back within {L['pp_s']:.0f} s)", f"حالات ping-pong بين عمليات handover (رجوع خلال {L['pp_s']:.0f} ث)"), str(len(D["pp"]))))
        if H["n"] >= 5:
            pp = 100.0 * len(D["pp"]) / H["n"]
            find.append(("!" if pp > L["pp_share"] else "+", T(f"Ping-pong: {len(D['pp'])} of {H['n']} handovers ({f(pp,0)}%, limit {L['pp_share']:.0f}%).", f"عدد حالات ping-pong: {len(D['pp'])} من {H['n']} عملية handover ({f(pp,0)}%، الحد {L['pp_share']:.0f}%).")))
        else:
            find.append(("?", T(f"{H['n']} handover(s) only: too few to judge ping-pong.", f"عدد عمليات handover هو {H['n']} فقط: لا يكفي للحكم على ping-pong.")))
        if H["per_min"] is not None and H["per_min"] > L["ho_min"] and H["n"] >= 5:
            find.append(("!", T(f"Many handovers: {f(H['per_min'])} per minute (limit {L['ho_min']:.0f}).", f"كثرة عمليات handover: {f(H['per_min'])} في الدقيقة (الحد {L['ho_min']:.0f}).")))
    else:
        rows.append((T(f"Quick returns to the cell left (within {L['pp_s']:.0f} s)", f"رجوع سريع إلى الخلية التي غودرت (خلال {L['pp_s']:.0f} ث)"), str(len(D["pp"]))))
        note.append(T("Without a signalling capture a change of cell can be a handover, a reselection in idle or a new connection. These are not called handovers here.",
                      "دون التقاط للرسائل قد يكون تغيير الخلية handover أو إعادة اختيار في وضع الخمول أو اتصالًا جديدًا. لذلك لا يسمّيها هذا التقرير handover."))
    if D["changes_from"] == "readings":
        note.append(T("Changes come from consecutive readings: a cell held between two readings is not seen.", "التغييرات مأخوذة من القراءات المتتالية: لا تظهر خلية خدمت بين قراءتين."))
    S.append((T("Mobility", "التنقّل"), note, rows))
    # PCI
    if D["nb_rows"]:
        if D["conflicts"]:
            rows = [(f"PCI {a} / {b} · {T('carrier', 'الحامل')} {e}" , T(f"{d['n']} readings, same PCI mod {'3 and mod 6' if d['mod6'] else '3'}, neighbour at best {d['best']:+.0f} dB", f"القراءات: {d['n']}، تساوي PCI {'mod 3 وmod 6' if d['mod6'] else 'mod 3'}، أقصى فارق للمجاورة {d['best']:+.0f} dB")) for (a, b, e), d in sorted(D["conflicts"].items(), key=lambda x: -x[1]["n"])[:10]]
            find.append(("!", T(f"PCI: {len(D['conflicts'])} pair(s) with the same PCI mod 3 within {L['pci_db']:.0f} dB on the same carrier.", f"خطة PCI: عدد الأزواج التي يتساوى فيها PCI mod 3 ضمن {L['pci_db']:.0f} dB على الحامل نفسه: {len(D['conflicts'])}.")))
        else:
            rows = []
            if D["nb_same"]:
                find.append(("+", T(f"PCI: no conflict found in the {D['nb_same']} readings that list a neighbour on the same carrier.", f"خطة PCI: لا تعارض في القراءات التي تذكر خلية مجاورة على الحامل نفسه (عددها {D['nb_same']}).")))
        S.append((T("PCI conflicts seen by the phone", "تعارضات PCI التي رآها الهاتف"), [T(f"Readings that list a neighbour on the same carrier: {D['nb_same']} of {D['nb_rows']}. A phone does not report every neighbour, so an empty list does not prove a clean plan.",
                  f"القراءات التي تذكر خلية مجاورة على الحامل نفسه: {D['nb_same']} من {D['nb_rows']}. لا يبلّغ الهاتف عن كل الخلايا المجاورة، فغيابها لا يثبت سلامة الخطة.")], rows))
    # 5G
    if D.get("nr"):
        n = D["nr"]
        rows = [(T("Readings with a 5G cell", "القراءات مع خلية 5G"), f"{f(n['share'],0)}%"), (T("SS-RSRP: mean / min / max (dBm)", "SS-RSRP: المتوسط / الأدنى / الأقصى (dBm)"), f"{f(n['mean'])} / {f(n['min'],0)} / {f(n['max'],0)}")]
        for a, b, x, y in n["stays"][:12]:
            rows.append((T("5G shown", "ظهرت 5G") + f" {hms(a)} - {hms(b)}", T(f"{b-a:.0f} s, level {f(x,0)} then {f(y,0)} dBm", f"المدة {b-a:.0f} ث، المستوى {f(x,0)} ثم {f(y,0)} dBm")))
        note = []
        if P and P["nr"]:
            for a, b, k in P["nr"][:12]:
                rows.append((T("Order of the network: 5G set up at", "أمر الشبكة: إعداد 5G عند") + f" {hms(a)}", (T("ended", "انتهت") + f" {hms(b)}: " if b else "") + T(k, NR_AR[k])))
        elif not P:
            note.append(T("Why 5G came or left is not known without a signalling capture.", "لا يُعرف سبب دخول 5G أو خروجها دون التقاط للرسائل."))
        S.append((T("5G NSA", "5G NSA"), note, rows))
    # BLER
    B = D["bler"]
    if B:
        if B["mean"] is not None:
            find.append(("!" if B["mean"] > 12 else "+", T(f"4G BLER while data flowed: {f(B['mean'])}% over {B['loaded']} readings (link adaptation aims at about 10%).", f"BLER في 4G أثناء تدفّق البيانات: {f(B['mean'])}% من {B['loaded']} قراءة (يستهدف تكيّف الوصلة نحو 10%).")))
        else:
            find.append(("?", T(f"BLER is not judged: only {B['loaded']} readings with {L['bler_mbps']:.0f} Mbps or more on 4G. An idle phone gives a BLER from a few small blocks.", f"لا حكم على BLER: عدد القراءات التي بلغت {L['bler_mbps']:.0f} Mbps أو أكثر على 4G هو {B['loaded']} فقط. يأتي BLER الهاتف الخامل من كتل قليلة وصغيرة.")))
    # internet
    if D["cuts"] or D["data_off"]:
        rows = [(T("Cut ending at", "انقطاع انتهى عند") + f" {hms(t)}", f"{s} s" + (T(" (still off at the stop)", " (ما زال مقطوعًا عند التوقف)") if o else "")) for t, s, o in D["cuts"]]
        note = [T("Mobile data was switched off by hand during the recording: not a network fault.", "عُطّلت بيانات الهاتف يدويًا أثناء التسجيل: ليس عطلًا في الشبكة.")] if D["data_off"] else []
        if D["cuts"]:
            find.append(("!", T(f"Internet: {len(D['cuts'])} cut(s) while the phone was recording, {sum(c[1] for c in D['cuts'])} s in all. The file does not say why.", f"الإنترنت: عدد الانقطاعات أثناء التسجيل {len(D['cuts'])}، والمجموع {sum(c[1] for c in D['cuts'])} ث. لا يذكر الملف السبب.")))
        S.append((T("Internet", "الإنترنت"), note, rows))
    if D["speed"]:
        S.append((T("Speed tests", "اختبارات السرعة"), [T("One phone at one moment: a low speed with a good signal can be the load of the cell, the backhaul or the test server.", "هاتف واحد في لحظة واحدة: قد تعود السرعة المنخفضة مع إشارة جيدة إلى حمل الخلية أو وصلة الموقع أو خادم الاختبار.")],
                  [(hms(s["t"]), f"DL {f(s['dl'])} · UL {f(s['ul'])} Mbps · ping {f(s['ping'],0)} ms") for s in D["speed"][:20]]))
    if D["g3"]["n"]:
        find.append(("?", T(f"3G readings: {D['g3']['n']}. They are kept out of the 4G figures.", f"قراءات 3G: {D['g3']['n']}. لا تدخل في أرقام 4G.")))
    if P:
        note = [T(f"Clock: the capture was moved by {P['offset_h']:+.2g} h to match the recording. It covers {f(P['cover'],0)}% of it.", f"الساعة: أُزيح الالتقاط بمقدار {P['offset_h']:+.2g} ساعة ليوافق التسجيل. وهو يغطي {f(P['cover'],0)}% منه.")]
        if P["other"]:
            note.append(T(f"The phone's other SIM opened {len(P['other'])} connection(s) ({', '.join(hms(t) for t in P['other'][:8])}). Their messages are left out.", f"فتحت الشريحة الأخرى في الهاتف اتصالات عددها {len(P['other'])} ({'، '.join(hms(t) for t in P['other'][:8])}). رسائلها مستبعدة."))
        if not P["own_known"]:
            note.append(T("The file does not name one operator, so the messages of two SIMs cannot be told apart.", "لا يذكر الملف مشغّلًا واحدًا، لذلك لا يمكن التمييز بين رسائل شريحتين."))
        S.append((T("Signalling capture", "التقاط الرسائل"), note, []))
    elif D["pcap_note"]:
        S.append((T("Signalling capture", "التقاط الرسائل"), [T("Not used: ", "لم يُستعمل: ") + D["pcap_note"]], []))
    S.append((T("Limits of this report", "حدود هذا التقرير"), [
        T("One phone and one pass: repeat at another hour before asking for a change in the network.", "هاتف واحد ومرور واحد: أعد القياس في ساعة أخرى قبل طلب تغيير في الشبكة."),
        T("The targets are working choices, not a standard. Replace them with those of your contract.", "الأهداف اختيارات عملية وليست معيارًا. استبدلها بأهداف عقدك."),
        T("Positions, site names and subscriber identities are left out on purpose.", "استُبعدت المواقع وأسماء الأبراج وهويات المشتركين عمدًا.")], []))
    return find, S


MARK = {"+": ("OK", "سليم", "#1b7f3b"), "!": ("CHECK", "للفحص", "#b3261e"), "?": ("NO VERDICT", "دون حكم", "#6b5b00")}


def chart(lte, ar):
    if len(lte) < 2:
        return ""
    t0, t1 = lte[0]["t"], max(lte[-1]["t"], lte[0]["t"] + 1)
    X = lambda t: 44 + 640 * (t - t0) / (t1 - t0)
    Y = lambda v: 12 + 150 * (-60 - max(-130, min(-60, v))) / 70
    seg, cur = [], []
    for a in lte:
        if cur and a["t"] - cur[-1]["t"] > 15:
            seg.append(cur)
            cur = []
        cur.append(a)
    seg.append(cur)
    g = "".join(f'<line x1="44" x2="684" y1="{Y(v):.0f}" y2="{Y(v):.0f}" stroke="#d5dae1"/><text x="40" y="{Y(v)+4:.0f}" text-anchor="end">{v}</text>' for v in (-70, -90, -110, -130))
    p = "".join('<polyline fill="none" stroke="#1565c0" stroke-width="2" points="' + " ".join(f"{X(r['t']):.1f},{Y(num(r['rsrp'])):.1f}" for r in s) + '"/>' for s in seg)
    ti = "RSRP على 4G (dBm)" if ar else "4G RSRP (dBm)"
    return f'<figure><figcaption>{ti}</figcaption><svg viewBox="0 0 700 196" role="img" aria-label="{ti}" direction="ltr">{g}{p}<text x="44" y="188">{hms(t0)}</text><text x="684" y="188" text-anchor="end">{hms(t1)}</text></svg></figure>'


LTR = re.compile(r"\d\d:\d\d:\d\d - \d\d:\d\d:\d\d|(?<![\w:/])[+-]\d[\d.]*(?: ?(?:dBm|dB))?|\d[\d.]* ?(?:dBm|dB|Mbps|%)")


def to_html(D, lte, name):
    out = []
    for ar in (False, True):
        # in Arabic text a signed number or a number with its unit must keep its own order
        e = (lambda x: LTR.sub(lambda m: f'<bdi dir="ltr">{m.group(0)}</bdi>', html.escape(x))) if ar else html.escape
        find, S = report(D, ar)
        h = ["تقرير اختبار القيادة", "النتائج", "البند", "القيمة"] if ar else ["Drive-test report", "Findings", "Item", "Value"]
        b = [f'<section lang="{"ar" if ar else "en"}" dir="{"rtl" if ar else "ltr"}"><h1>{h[0]}</h1><p class="m"><bdi>{e(name)}</bdi> · <bdi>{datetime.fromtimestamp(D["start"], timezone.utc):%Y-%m-%d} {hms(D["start"])} - {hms(D["end"])}</bdi> · <bdi>4G: {D["n4"]}, 5G: {D["n5"]}</bdi></p><h2>{h[1]}</h2><ul class="f">']
        for k, x in find:
            m = MARK[k]
            b.append(f'<li><span style="background:{m[2]}">{m[1 if ar else 0]}</span> {e(x)}</li>')
        b.append("</ul>" + chart(lte, ar))
        for title, notes, rows in S:
            b.append(f"<h2>{e(title)}</h2>" + "".join(f"<p>{e(x)}</p>" for x in notes))
            if rows:
                b.append(f"<table><tr><th>{h[2]}</th><th>{h[3]}</th></tr>" + "".join(f'<tr><td>{e(a)}</td><td><bdi>{e(c)}</bdi></td></tr>' for a, c in rows) + "</table>")
        out.append("".join(b) + "</section>")
    css = ("body{font:15px/1.6 system-ui,'Noto Naskh Arabic',sans-serif;color:#1b2430;background:#fff;max-width:760px;margin:auto;padding:16px}h1{font-size:24px}h2{font-size:17px;margin:26px 0 6px;border-bottom:1px solid #d5dae1}"
           ".m{color:#5a6675}.f{list-style:none;padding:0}.f li{margin:8px 0}.f span{color:#fff;border-radius:4px;padding:1px 8px;font-size:12px}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e4e8ee;padding:6px;text-align:start;vertical-align:top;overflow-wrap:anywhere}"
           "th{background:#f1f4f8;white-space:nowrap}figure{margin:12px 0}svg{width:100%;font-size:15px;fill:#5a6675}section+section{margin-top:48px;border-top:3px solid #1565c0}@media print{section+section{break-before:page;border:0}}")
    return f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Drive-test report</title><style>{css}</style></head><body>{"".join(out)}<footer class="m">drive-test-analyst {VERSION}</footer></body></html>'


def to_md(D, name):
    out = []
    for ar in (False, True):
        find, S = report(D, ar)
        out.append(f"# {'تقرير اختبار القيادة' if ar else 'Drive-test report'}\n\n{name}\n")
        out += [f"- **{MARK[k][1 if ar else 0]}** {x}" for k, x in find]
        for title, notes, rows in S:
            out.append(f"\n## {title}\n")
            out += [x + "\n" for x in notes]
            if rows:
                out.append(("| البند | القيمة |" if ar else "| Item | Value |") + "\n|---|---|")
                out += ["| " + a.replace("|", "/") + " | " + c.replace("|", "/") + " |" for a, c in rows]
        out.append("\n---\n")
    return "\n".join(out)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("csv")
    p.add_argument("--pcap")
    p.add_argument("--out", default=".")
    p.add_argument("--map", action="append", default=[], metavar="NAME=COLUMN", help="name a column: " + ", ".join(ALIAS))
    p.add_argument("--limit", action="append", default=[], metavar="NAME=VALUE", help="change a limit: " + ", ".join(f"{k}={v:g}" for k, v in LIM.items()))
    a = p.parse_args(argv)
    maps, lim = {}, dict(LIM)
    for x in a.map:
        k, _, v = x.partition("=")
        if k not in ALIAS or not v:
            p.error(f"--map {x}")
        maps[k] = v
    for x in a.limit:
        k, _, v = x.partition("=")
        if k not in LIM or num(v) is None:
            p.error(f"--limit {x}")
        lim[k] = num(v)
    rows, bad, col = load(a.csv, maps)
    if not rows:
        raise SystemExit("no row with a readable time")
    msgs, why = (None, None)
    if a.pcap:
        msgs, why = read_pcap(a.pcap)
    D = analyse(rows, lim, msgs, why, has_tech=bool(col["tech"]))
    lte = [r for r in rows if r["k"] == "LTE" and num(r["rsrp"]) is not None and -140 <= num(r["rsrp"]) <= -43]
    os.makedirs(a.out, exist_ok=True)
    name = os.path.basename(a.csv)
    base = os.path.join(a.out, os.path.splitext(name)[0] + "_report")
    with open(base + ".html", "w", encoding="utf-8") as h:
        h.write(to_html(D, lte, name))
    with open(base + ".md", "w", encoding="utf-8") as h:
        h.write(to_md(D, name))
    D2 = dict(D, conflicts=[dict(pci=k[:2], arfcn=k[2], **v) for k, v in D["conflicts"].items()], unreadable_rows=bad, version=VERSION)
    with open(base + ".json", "w", encoding="utf-8") as h:
        json.dump(D2, h, ensure_ascii=False, indent=1)
    for k, x in report(D, False)[0]:
        print(f"[{MARK[k][0]}] {x}")
    if D["pcap_note"]:
        print("[capture not used]", D["pcap_note"])
    if bad:
        print(f"[rows skipped] {bad} without a readable time")
    print("written:", base + ".html / .md / .json")


if __name__ == "__main__":
    main()
