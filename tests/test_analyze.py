"""python3 -m unittest discover -s tests   (no network, no tshark needed)"""
import importlib.util, json, os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("analyze", os.path.join(HERE, "..", "scripts", "analyze.py"))
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)
OWN, OTHER = (1, 1), (1, 2)


def m(t, info, up=False, target=None, plmn=None, nr=None):
    return dict(t=float(t), up=up, info=info, target=target, plmn=plmn, nr=nr)


class Capture(unittest.TestCase):
    ch = [(101.0, (10, 1850), (13, 1850)), (106.0, (13, 1850), (10, 1850))]

    def test_new_connection_is_not_a_handover(self):
        ms = [m(100.5, "RRCConnectionRequest", True), m(100.7, "Tracking area update accept", plmn=OWN), m(105.5, "RRCConnectionReconfiguration", target=10)]
        self.assertEqual(["new connection", "handover"], A.capture(ms, OWN, self.ch)["kinds"])

    def test_other_sim_is_left_out(self):
        ms = [m(50, "RRCConnectionRequest", True), m(50.3, "Tracking area update accept", plmn=OTHER), m(51, "RRCConnectionReconfiguration", target=13), m(52, "RRCConnectionRelease")]
        c = A.capture(ms, OWN, [(51.0, (10, 1850), (13, 1850))])
        self.assertEqual(1, len(c["other"]))
        self.assertEqual(["unknown"], c["kinds"])
        self.assertEqual(0, c["commands"])

    def test_identity_alone_does_not_prove_another_sim(self):
        ms = [m(50, "RRCConnectionRequest", True), m(50.3, "Identity response", True, plmn=OTHER), m(52, "RRCConnectionRelease")]
        self.assertEqual([], A.capture(ms, OWN, [])["other"])

    def test_idle(self):
        ms = [m(10, "RRCConnectionRequest", True), m(20, "RRCConnectionRelease"), m(300, "Paging")]
        self.assertEqual(["idle reselection"], A.capture(ms, OWN, [(200.0, (10, 1850), (13, 1850))])["kinds"])

    def test_why_5g_left(self):
        ms = [m(1, "RRCConnectionReconfiguration", nr="setup"), m(5, "RRCConnectionReconfiguration", nr="release"), m(8, "RRCConnectionReconfiguration", nr="setup"),
              m(12, "RRCConnectionRequest", True), m(12.2, "Tracking area update accept", plmn=OWN), m(13, "RRCConnectionReconfiguration", nr="setup")]
        self.assertEqual(["5G released by the network", "new connection opened by the phone", "still on at the end of the capture"], [x[2] for x in A.capture(ms, OWN, [])["nr"]])

    def test_clock_offset(self):
        self.assertEqual(3600, A.zone([m(1000, "a"), m(1600, "b")], 4600.0, 5200.0))
        self.assertIsNone(A.zone([m(0, "a"), m(10, "b")], 9e8, 9e8 + 10))


class Sheet(unittest.TestCase):
    def run_csv(self, text, *args):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "x.csv")
        with open(p, "w", encoding="utf-8") as h:
            h.write(text)
        so, sys.stdout = sys.stdout, open(os.devnull, "w")
        try:
            A.main([p, "--out", d, *args])
        finally:
            sys.stdout.close()
            sys.stdout = so
        with open(os.path.join(d, "x_report.json"), encoding="utf-8") as h:
            data = json.load(h)
        with open(os.path.join(d, "x_report.html"), encoding="utf-8") as h:
            return data, h.read()

    def test_sample(self):
        with open(os.path.join(HERE, "..", "examples", "sample_drive.csv"), encoding="utf-8") as h:
            d, page = self.run_csv(h.read())
        self.assertFalse(d["ho"]["proven"])
        self.assertEqual(1, len(d["pp"]))      # 10 > 13 > 10 in 4 s; the next return takes 16 s
        self.assertTrue(any(x["pci"] == [10, 13] for x in d["conflicts"]))
        self.assertEqual(24, d["cuts"][0][1])
        self.assertIsNotNone(d["bler"]["mean"])
        self.assertIn('dir="rtl"', page)

    def test_idle_bler_and_no_service_marker(self):
        t = "time,tech,rsrp,bler,lte_dl_phy_mbps\n" + "".join(f"2026-01-15 10:00:{i:02d},LTE,{-201 if i == 5 else -90},40,0.01\n" for i in range(40))
        d, _ = self.run_csv(t)
        self.assertIsNone(d["bler"]["mean"])
        self.assertEqual((39, -90), (d["n4"], d["rsrp"]["min"]))

    def test_other_tool_columns(self):
        d, _ = self.run_csv("Zeit,Signal\n2026-01-15 10:00:00,-90\n2026-01-15 10:00:02,-95\n", "--map", "time=Zeit", "--map", "rsrp=Signal")
        self.assertEqual(2, d["n4"])

    def test_text_of_the_file_is_escaped(self):
        _, page = self.run_csv("time,tech,pci,arfcn,rsrp\n2026-01-15 10:00:00,LTE,<script>alert(1)</script>,1,-90\n")
        self.assertNotIn("<script>", page)

    def test_position_and_site_are_not_written(self):
        _, page = self.run_csv("time,tech,rsrp,lat,lon,site\n2026-01-15 10:00:00,LTE,-90,12.345678,3.456789,Secret Site\n")
        for x in ("12.345678", "Secret Site"):
            self.assertNotIn(x, page)


if __name__ == "__main__":
    unittest.main()
