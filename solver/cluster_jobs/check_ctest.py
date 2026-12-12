"""Do not hide CTest failures: accept only the already documented A cap.
Also enforce the coordinator's minimum solved counts, including option runs.
"""
import re
import sys
import xml.etree.ElementTree as ET

root = ET.parse(sys.argv[1]).getroot()
allowed = {"ablazione_A", "incrementali_ablazione", "mobilita_ablazione", "invecchiamento_ablazione", "periodica_ablazione",
           "lab1_ablazione"}
bad = []
for case in root.iter("testcase"):
    name = case.attrib["name"]
    output = "\n".join(case.itertext())
    if case.find("skipped") is not None:
        bad.append((name, "SKIPPED"))
    if case.find("failure") is not None and name not in allowed:
        bad.append((name, "FAILED"))
    if name in allowed:
        for m in (1, 2):
            n = re.search(r"risolti m=%d: (\d+)" % m, output)
            if not n or int(n[1]) < 229:
                bad.append((name, "risolti m=%d below 229" % m))
        for line in output.splitlines():
            if line.startswith("ERRORE:") and "quota non raggiunta:" not in line:
                bad.append((name, line))
            if "ERRORE: quota non raggiunta:" in line and "perde k=5:" not in line:
                bad.append((name, line))
        for m, side, minimum in ((1, "B", 16), (1, "W", 13), (2, "B", 16), (2, "W", 13)):
            n = re.search(r"m=%d %s\s+perde\s+k=5: (\d+) / 20" % (m, side), output)
            if not n or int(n[1]) < minimum:
                bad.append((name, "k=5 %s m=%d below %d" % (side, m, minimum)))
assert not bad, bad
print("CTest: only the documented ablation cap failures, solved counts not worse than round 1")
