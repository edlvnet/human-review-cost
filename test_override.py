"""Prove the override path works: edit inputs.csv, rerun, numbers follow."""
import re
import shutil
import subprocess

BACKUP = "inputs.csv.bak"
shutil.copy("inputs.csv", BACKUP)
original = open("inputs.csv", encoding="utf-8").read()

try:
    edited = original.replace('"Review throughput, raised floor",40,', '"Review throughput, raised floor",20,')
    assert edited != original, "row not found"
    open("inputs.csv", "w", encoding="utf-8").write(edited)

    out = subprocess.run(["python3", "model.py"], capture_output=True, text=True, check=True).stdout
    hit = [ln for ln in out.splitlines() if "| 20 |" in ln]
    print("with inputs.csv throughput=20:")
    print("  ", hit[0] if hit else "NO ROW FOUND")
    ok = bool(hit) and "1.619" in hit[0]
    print("  override applied:", ok)

finally:
    shutil.copy(BACKUP, "inputs.csv")
    import os
    os.remove(BACKUP)

out2 = subprocess.run(["python3", "model.py"], capture_output=True, text=True, check=True).stdout
restored = [ln for ln in out2.splitlines() if re.match(r"\|\s*40\s*\|", ln)]
print("restored:", restored[0] if restored else "MISSING")
print("PASS" if ok and restored and "0.810" in restored[0] else "FAIL")
