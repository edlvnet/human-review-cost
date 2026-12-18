"""Word count + mechanical figure cross-check for a draft against the model output.

Usage:
    python3 check_draft.py [draft.md] [model_output.txt]

Both arguments are optional. With no arguments the script reads ``draft.md``
and ``model_output.txt`` from its own directory, which is how the repository
ships, so a fresh clone runs it with no setup. Point it at another draft with
the first argument, for example:

    python3 check_draft.py v2-plain-academic.md

Exit code is 0 when every check passes, 1 when a table cell contradicts the
model or a dollar figure cannot be traced.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _resolve(arg, default):
    if arg:
        return arg if os.path.exists(arg) else os.path.join(HERE, arg)
    return os.path.join(HERE, default)


draft_path = _resolve(sys.argv[1] if len(sys.argv) > 1 else None, "draft.md")
model_path = _resolve(sys.argv[2] if len(sys.argv) > 2 else None, "model_output.txt")

for label, path in (("draft", draft_path), ("model output", model_path)):
    if not os.path.exists(path):
        sys.exit(
            f"error: {label} not found at {path}\n"
            "       run this script from the repository directory, or pass the path:\n"
            "       python3 check_draft.py <draft.md> [model_output.txt]"
        )

raw = open(draft_path, encoding="utf-8").read()
body = raw.split("<!-- EDITORIAL NOTES")[0]
fm_end = body.find("\n---\n", 4)
body = body[fm_end + 5:]

# split off the Sources section (reference list, not prose)
src_i = body.find("\n## Sources")
prose_block = body[:src_i]

no_tables = "\n".join(l for l in prose_block.splitlines() if not l.strip().startswith("|"))
# metadata lines (TL;DR / Category / Yoast / Meta / Format) are CMS fields, count separately
meta = [l for l in no_tables.splitlines() if l.startswith("**TL;DR") or l.startswith("**Category") or l.startswith("**Yoast") or l.startswith("**Meta") or l.startswith("**Format")]
prose_only = "\n".join(l for l in no_tables.splitlines() if l not in meta)

def wc(t):
    return len(re.findall(r"[A-Za-z0-9$%€][\w'’$%.,\-–—]*", t))

print("draft:", draft_path)
print("prose words (no tables, no metadata block, no Sources):", wc(prose_only))
print("CMS metadata block words (TL;DR + taxonomy lines):", wc("\n".join(meta)))
print("TL;DR alone:", wc([l for l in meta if l.startswith("**TL;DR")][0]) if any(l.startswith("**TL;DR") for l in meta) else 0)
print("So-what rule sentence words:", wc([l for l in prose_only.splitlines() if l.startswith("**Put the review share")][0]) if any(l.startswith("**Put the review share") for l in prose_only.splitlines()) else 0)

model = open(model_path, encoding="utf-8").read()
model_nums = set()
for m in re.finditer(r"([0-9][0-9,]*\.?[0-9]*)", model):
    try:
        model_nums.add(round(float(m.group(1).replace(",", "")), 3))
    except ValueError:
        pass
QUOTED = {0.012, 0.03, 0.02, 0.04, 0.08, 8.77, 8.06, 51.0, 11.0, 12.0, 24.3, 15.4,
          21.53, 22.40, 24.58, 15.0, 18.0, 30.0, 40.0, 60.0, 1.5, 2.5, 2.080, 170.0,
          44770.0, 38.55, 25.63, 1620, 0.178}

bad = []
for m in re.finditer(r"\$([0-9][0-9,]*(?:\.[0-9]+)?)", body):
    val = round(float(m.group(1).replace(",", "")), 3)
    if val in model_nums or val in QUOTED:
        continue
    if any(abs(n - val) < 0.006 or (val >= 20 and abs(n - val) / val < 0.01) for n in model_nums):
        continue
    bad.append((m.group(0), body[max(0, m.start() - 55):m.end() + 25].replace("\n", " ")))
print("\nunmatched $ figures:", len(bad))
for t, c in bad:
    print("  ", t, "|", c)

links = re.findall(r"https://blulama\.com/[a-z0-9\-/]+", body)
print("\ninternal links in body:", links)
print("blockquote/markdown links to blulama:", re.findall(r"\]\(https://blulama\.com/[^)]+\)", body))
print("H2 sections:", re.findall(r"(?m)^## (.+)$", body))

# ---------------------------------------------------------------------------
# table cell cross-check: the draft's sensitivity table must equal the model's
# ---------------------------------------------------------------------------
def table_after(text, heading):
    """Rows of the first markdown table that follows a heading, as cell lists."""
    i = text.find(heading)
    if i < 0:
        return []
    rows = []
    for line in text[i:].splitlines()[1:]:
        s = line.strip()
        if s.startswith("|"):
            rows.append([c.strip() for c in s.strip("|").split("|")])
        elif rows:
            break
    return rows

def pcts(cells):
    return re.findall(r"-?[0-9]+\.[0-9]%", " ".join(cells))

model_rows = table_after(model, "== SENSITIVITY")
draft_rows = table_after(prose_block, "| Input moved")

failures = []
if len(model_rows) != len(draft_rows):
    failures.append(f"row count differs: draft {len(draft_rows)} vs model {len(model_rows)}")
else:
    # both tables carry the same five rows in the same order; match positionally
    for r, m in zip(draft_rows[1:], model_rows[1:]):
        for d_cell, m_cell in zip(r[1:4], m[1:4]):
            d_money = re.findall(r"\$[0-9.]+", d_cell)
            m_money = re.findall(r"\$[0-9.]+", m_cell)
            if d_money != m_money:
                failures.append(f"{r[0]}: draft {d_cell!r} vs model {m_cell!r}")
        if pcts(r[4]) != pcts(m[4]):
            failures.append(f"{r[0]}: swing {r[4]!r} vs model {m[4]!r}")

print("\nsensitivity table vs model:", "MATCH" if not failures else "MISMATCH")
for f in failures:
    print("  ", f)

sys.exit(1 if (failures or bad) else 0)
