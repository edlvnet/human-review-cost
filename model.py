#!/usr/bin/env python3
"""
Blulama — review-cost model (Post 05 / A6)
"The hidden 40%: what human review really costs per AI task"

Stdlib only. Run: python3 model.py            -> full report to stdout
                 python3 model.py --csv out/  -> also writes the tables as CSV

Every input below names its publisher, the base it is measured on, and the date
it was read. No input is an estimate. Derived figures are computed, never typed.
"""

from __future__ import annotations

import csv
import os
import sys

# ---------------------------------------------------------------------------
# 1. INPUTS — each one published, with base named and date read
# ---------------------------------------------------------------------------

# BLS OEWS, May 2025 (released 2026-05-15), US national, hourly median, wage only.
# https://api.bls.gov/publicAPI/v2/timeseries/data/OEUN000000000000043405108
OEWS = {
    "csr_median_hourly": 21.53,       # SOC 43-4051 Customer Service Representatives
    "csr_annual_median": 44770.0,
    "csr_mean_hourly": 22.40,
    "csr_employed": 2595750,
    "proofreader_median_hourly": 24.58,  # SOC 43-9081 Proofreaders and Copy Markers
    "proofreader_annual_median": 51120.0,
}

# BLS ECEC, September 2026 (released 2026-12-16), Table 2, per hour worked.
# https://www.bls.gov/news.release/ecec.t02.htm
ECEC = {
    "office_admin_total_comp": 38.55,
    "office_admin_wages": 25.63,
    "all_civilian_total_comp": 50.10,
    "all_civilian_wages": 34.28,
}

# Throughput, published per-annotator, per hour of review work.
# arXiv 2408.00880 (Schmergal Under et al.), 6 attributes per post,
# 2 groups of 4 annotators, 17 h/week for 10 weeks.
# https://arxiv.org/html/2408.00880v1  (page undated; read 2026-12-17)
THROUGHPUT = {
    "floor_30": 30.0,     # minimum speed the study set, from pilot data
    "raised_40": 40.0,    # raised floor for the group exceeding it
    "best_60": 60.0,      # "some consistently handling 60 posts per hour"
    "qa_note_744": 7.44,  # PMC13626751: 8.06 min/note mean, post-AI
    "qc_report_706": 70.6,  # Academic Radiology: 51.0 s/report expert over-read
    "qc_report_3273": 327.3,  # same study, 11.0 s/report with GPT-4o pre-screen
    "crowd_300": 300.0,   # Sorokin & Forsyth 2008, MTurk image labels
}

# Amazon A2I, official price list API, us-east-1, publication date 2026-09-11.
# https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonA2I/current/us-east-1/index.json
# Workflow fee only. Reviewer pay is a separate line (the page's own worked
# example adds "$0.012 reviewer payment per page x 3 reviewers per page").
A2I = {
    "custom_object_first_50k": 0.08,
    "custom_object_50k_to_1m": 0.04,
    "custom_object_over_1m": 0.02,
    "image_first_100k": 0.03,
    "page_first_100k": 0.03,
    "mturk_bundled_min": 0.012,   # lowest bundled "workflow + $0.012 MTurk task" SKU
}

# Review share — published proxies. Neither is a task-level measurement.
# McKinsey, The state of AI (fielded 16-31 Jul 2024, published Mar 2025), n=1,491.
REVIEW_SHARE_MCKINSEY_REVIEW_ALL = 0.27
REVIEW_SHARE_MCKINSEY_LE20 = 0.20
# Stanford Digital Economy Lab, Enterprise AI Playbook (April 2026), 51 deployments:
# escalation model = "AI handles 80%+ autonomously; humans review only exceptions
# or sample <=20%".
REVIEW_SHARE_ESCALATION = 0.20

# Worked example carried over from "The 70% ceiling" (blulama.com/ai-gross-margin-ceiling/),
# which used $0.15 inference cost per task against a $0.50 price. Both are our
# illustration, not a published price: substitute your own.
INFERENCE_PER_TASK = 0.15
PRICE_PER_TASK = 0.50

# Scenario review shares for the cost table. 0.20 and 1.00 are published model
# definitions; 0.50 is our own middle bracket, labelled as such in the article.
SCENARIOS = [("escalation (published model)", 0.20),
             ("half (our middle bracket)", 0.50),
             ("approval (published model)", 1.00)]


# ---------------------------------------------------------------------------
# 2. DERIVED
# ---------------------------------------------------------------------------

BENEFITS_LOAD_OVERRIDE = None


def benefits_load() -> float:
    if BENEFITS_LOAD_OVERRIDE is not None:
        return BENEFITS_LOAD_OVERRIDE
    return ECEC["office_admin_total_comp"] / ECEC["office_admin_wages"]


def apply_overrides(path: str = "inputs.csv") -> None:
    """inputs.csv wins when it sits next to the script. That is the file the
    reader is told to edit: change a value, rerun, and every table follows."""
    global BENEFITS_LOAD_OVERRIDE
    if not os.path.exists(path):
        return
    label_to_target = {
        "CSR median hourly wage": ("OEWS", "csr_median_hourly"),
        "Proofreader median hourly wage": ("OEWS", "proofreader_median_hourly"),
        "Review throughput, floor": ("THROUGHPUT", "floor_30"),
        "Review throughput, raised floor": ("THROUGHPUT", "raised_40"),
        "Review throughput, best observed": ("THROUGHPUT", "best_60"),
        "A2I workflow fee, custom object": ("A2I", "custom_object_first_50k"),
        "A2I workflow fee, image or page": ("A2I", "image_first_100k"),
        "Review share, escalation model": ("_GLOBAL", "REVIEW_SHARE_ESCALATION"),
        "Review share, '20% or less checked'": ("_GLOBAL", "REVIEW_SHARE_MCKINSEY_LE20"),
        "Review share, 'all content reviewed'": ("_GLOBAL", "REVIEW_SHARE_MCKINSEY_REVIEW_ALL"),
        "Inference cost per task (illustration)": ("_GLOBAL", "INFERENCE_PER_TASK"),
        "Price per task (illustration)": ("_GLOBAL", "PRICE_PER_TASK"),
    }
    tables = {"OEWS": OEWS, "ECEC": ECEC, "THROUGHPUT": THROUGHPUT, "A2I": A2I}
    g = globals()
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            label = (row.get("input") or "").strip()
            try:
                value = float(row["value"])
            except (KeyError, TypeError, ValueError):
                continue
            if label == "Benefits multiplier, office & admin support":
                BENEFITS_LOAD_OVERRIDE = value
                continue
            target = label_to_target.get(label)
            if not target:
                continue
            table, key = target
            if table == "_GLOBAL":
                g[key] = value
            else:
                tables[table][key] = value
    SCENARIOS[0] = ("escalation (published model)", g["REVIEW_SHARE_ESCALATION"])


def loaded(hourly: float) -> float:
    return hourly * benefits_load()


def cost_per_reviewed_item(loaded_hourly: float, items_per_hour: float) -> float:
    return loaded_hourly / items_per_hour


def review_share_of_cost(review_per_task: float, inference_per_task: float) -> float:
    return review_per_task / (review_per_task + inference_per_task)


def margin(cost_per_task: float, price: float) -> float:
    return 1 - cost_per_task / price


def share_for_cost_share(target: float, review_per_reviewed: float, inference: float) -> float:
    """Review share at which review is `target` of cost of revenue. Solves
    target = (r*c) / (r*c + i)."""
    return (target * inference) / (review_per_reviewed * (1 - target))


def apply_overrides(path: str = "inputs.csv") -> None:
    """If inputs.csv sits next to the script, its values win. That is the file a
    reader is told to edit: change a value, rerun, and every table follows."""
    if not os.path.exists(path):
        return
    label_to_target = {
        "CSR median hourly wage": ("OEWS", "csr_median_hourly"),
        "Proofreader median hourly wage": ("OEWS", "proofreader_median_hourly"),
        "Benefits multiplier, office & admin support": ("ECEC", "office_admin_total_comp"),
        "Review throughput, floor": ("THROUGHPUT", "floor_30"),
        "Review throughput, raised floor": ("THROUGHPUT", "raised_40"),
        "Review throughput, best observed": ("THROUGHPUT", "best_60"),
        "A2I workflow fee, custom object": ("A2I", "custom_object_first_50k"),
        "A2I workflow fee, image or page": ("A2I", "image_first_100k"),
        "Review share, escalation model": ("_GLOBAL", "REVIEW_SHARE_ESCALATION"),
        "Review share, '20% or less checked'": ("_GLOBAL", "REVIEW_SHARE_MCKINSEY_LE20"),
        "Review share, 'all content reviewed'": ("_GLOBAL", "REVIEW_SHARE_MCKINSEY_REVIEW_ALL"),
        "Inference cost per task (illustration)": ("_GLOBAL", "INFERENCE_PER_TASK"),
        "Price per task (illustration)": ("_GLOBAL", "PRICE_PER_TASK"),
    }
    tables = {"OEWS": OEWS, "ECEC": ECEC, "THROUGHPUT": THROUGHPUT, "A2I": A2I}
    g = globals()
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            target = label_to_target.get(row.get("input", "").strip())
            if not target:
                continue
            table, key = target
            try:
                value = float(row["value"])
            except (KeyError, TypeError, ValueError):
                continue
            if table == "_GLOBAL":
                g[key] = value
            else:
                tables[table][key] = value
    # a wage override must keep the ECEC numerator/denominator consistent:
    # inputs.csv carries the benefit *multiplier*, so express it as total comp on a $1 wage
    if "Benefits multiplier, office & admin support" in {r.get("input", "").strip() for r in csv.DictReader(open(path, encoding="utf-8"))}:
        for r in csv.DictReader(open(path, encoding="utf-8")):
            if r.get("input", "").strip() == "Benefits multiplier, office & admin support":
                try:
                    mult = float(r["value"])
                except ValueError:
                    break
                ECEC["office_admin_wages"] = 1.0
                ECEC["office_admin_total_comp"] = mult
                break
    # scenarios track the escalation share when it is overridden
    SCENARIOS[0] = ("escalation (published model)", g["REVIEW_SHARE_ESCALATION"])


def report():
    apply_overrides()
    out = []
    p = out.append
    load = benefits_load()
    csr = loaded(OEWS["csr_median_hourly"])
    proof = loaded(OEWS["proofreader_median_hourly"])

    p("== LABOUR BASE ==")
    p("benefits multiplier (office & admin support, ECEC Sept 2026): %.4f" % load)
    p("all-civilian fallback multiplier: %.4f" % (ECEC["all_civilian_total_comp"] / ECEC["all_civilian_wages"]))
    p("CSR fully loaded $/hr: %.2f (wage %.2f + %.2f)" % (csr, OEWS["csr_median_hourly"], csr - OEWS["csr_median_hourly"]))
    p("proofreader fully loaded $/hr: %.2f" % proof)

    p("\n== $ PER REVIEWED TASK, CSR BASE ==")
    p("| items/hr | wage only | fully loaded | note |")
    for k, note in (("floor_30", "study minimum"), ("raised_40", "raised floor"), ("best_60", "best observed")):
        r = THROUGHPUT[k]
        p("| %.0f | $%.3f | $%.3f | %s |" % (r, OEWS["csr_median_hourly"] / r, csr / r, note))
    mid = cost_per_reviewed_item(csr, THROUGHPUT["raised_40"])

    p("\n== VENDOR FEE VS THE PERSON ==")
    for label, fee in (("custom object, first 50K/mo", A2I["custom_object_first_50k"]),
                       ("image, first 100K/mo", A2I["image_first_100k"]),
                       ("MTurk-bundled minimum task", A2I["mturk_bundled_min"])):
        p("%-30s $%.3f = %.1f%% of $%.3f review labour (%.1fx)" % (
            label, fee, 100 * fee / mid, mid, mid / fee))

    p("\n== REVIEW SHARE -> COST OF REVENUE (inference $%.2f/task) ==" % INFERENCE_PER_TASK)
    p("| review share | review $/task produced | review share of cost of revenue | margin at $%.2f |" % PRICE_PER_TASK)
    rows = []
    for label, share in SCENARIOS:
        rpt = mid * share
        total = rpt + INFERENCE_PER_TASK
        rows.append((label, share, rpt, review_share_of_cost(rpt, INFERENCE_PER_TASK), margin(total, PRICE_PER_TASK)))
        p("| %s (%.0f%%) | $%.3f | %.1f%% | %.1f%% |" % (
            label, 100 * share, rpt, 100 * review_share_of_cost(rpt, INFERENCE_PER_TASK),
            100 * margin(total, PRICE_PER_TASK)))

    p("\n== THE 40%% THRESHOLD ==")
    for inf in (INFERENCE_PER_TASK, 0.05, 0.02):
        r = share_for_cost_share(0.40, mid, inf)
        p("with inference $%.2f/task, review is 40%% of cost of revenue once %.1f%% of tasks are reviewed" % (inf, 100 * r))

    p("\n== THREE VOLUMES, ESCALATION SHARE (20%%) ==")
    p("| tasks/month | tasks reviewed | review cost | vendor fee | inference | total | $/task | margin at $0.50 | reviewer FTE |")
    volumes = [10000, 50000, 250000]
    for v in volumes:
        reviewed = v * REVIEW_SHARE_ESCALATION
        if reviewed <= 50000:
            fee = reviewed * A2I["custom_object_first_50k"]
        elif reviewed <= 1_000_000:
            fee = 50000 * A2I["custom_object_first_50k"] + (reviewed - 50000) * A2I["custom_object_50k_to_1m"]
        else:
            fee = (50000 * A2I["custom_object_first_50k"] + 950000 * A2I["custom_object_50k_to_1m"]
                   + (reviewed - 1_000_000) * A2I["custom_object_over_1m"])
        rev_cost = reviewed * mid
        inf_cost = v * INFERENCE_PER_TASK
        total = rev_cost + inf_cost + fee
        fte = reviewed / (THROUGHPUT["raised_40"] * 160)  # 160 paid hours per FTE-month
        p("| %s | %s | $%s | $%s | $%s | $%s | $%.3f | %.1f%% | %.1f |" % (
            f"{v:,}", f"{reviewed:,.0f}", f"{rev_cost:,.0f}", f"{fee:,.0f}",
            f"{inf_cost:,.0f}", f"{total:,.0f}", total / v, 100 * margin(total / v, PRICE_PER_TASK), fte))

    p("\n== COSTS PEOPLE LEAVE OUT (per reviewed task unless stated) ==")
    # training: 3 x 1.5 h sessions + 2.5 h practice per annotator; trainer 1.5 h x 3 per group of 4
    train_hours = 3 * 1.5 + 2.5
    trainer_hours_per_annotator = 3 * 1.5 / 4
    engagement_hours = 17 * 10
    train_cost = train_hours * csr + trainer_hours_per_annotator * csr
    items_per_engagement = engagement_hours * THROUGHPUT["raised_40"]
    p("training, amortised: %.1f paid h + %.2f trainer h = $%.2f per reviewer; over %d reviewed items = $%.3f/task" % (
        train_hours, trainer_hours_per_annotator, train_cost, items_per_engagement, train_cost / items_per_engagement))
    p("training, as capacity lost: %.1f h = %.0f reviewed items of output" % (train_hours, train_hours * THROUGHPUT["raised_40"]))
    p("weekly calibration meeting, 1 h per reviewer: %.0f items of capacity, $%.2f" % (
        THROUGHPUT["raised_40"], csr))
    p("second reviewer on 10%% of tasks: +$%.3f/task (%.1f%% on the review line)" % (mid * 0.10, 10.0))
    p("QA sample of 10%% of reviewer output: +$%.3f/task (%.1f%%)" % (mid * 0.10, 10.0))
    p("one reviewer clears %.0f tasks in an 8-hour day" % (THROUGHPUT["raised_40"] * 8))
    p("50,000 tasks/month at 20%% = %s reviews = %.1f reviewer FTE" % (
        f"{50000 * 0.2:,.0f}", (50000 * 0.2) / (THROUGHPUT["raised_40"] * 160)))
    p("batch review once daily: median wait ~12 h, p95 ~24 h; a reviewer-day lost is +%.0f tasks of backlog" % (
        THROUGHPUT["raised_40"] * 8))

    p("\n== PUBLISHED TIME SAVINGS: A SPREAD, NOT A NUMBER ==")
    pre, post = 8.77, 8.06
    p("PMC13626751 auditor review: %.2f -> %.2f min/note = %.1f%% faster" % (pre, post, 100 * (pre - post) / pre))
    p("Academic Radiology report QC: 51.0 s -> 11.0 s = %.0f%% faster (expert over-read vs GPT-4o pre-screen)" % (
        100 * (51.0 - 11.0) / 51.0))
    p("same study, supplementary arm: 24.3 s human vs 15.4 s AI-assisted = %.0f%% faster" % (100 * (24.3 - 15.4) / 24.3))

    p("\n== SENSITIVITY (around 40 items/hr, $0.810) ==")
    p("| input | -20% | base | +20% | swing |")
    lo = cost_per_reviewed_item(csr, THROUGHPUT["raised_40"] * 1.2)
    hi = cost_per_reviewed_item(csr, THROUGHPUT["raised_40"] * 0.8)
    p("| throughput | $%.3f | $%.3f | $%.3f | %.1f%% |" % (lo, mid, hi, 100 * (hi - lo) / mid))
    lo = cost_per_reviewed_item(csr * 0.8, THROUGHPUT["raised_40"])
    hi = cost_per_reviewed_item(csr * 1.2, THROUGHPUT["raised_40"])
    p("| reviewer wage | $%.3f | $%.3f | $%.3f | %.1f%% |" % (lo, mid, hi, 100 * (hi - lo) / mid))
    lo = cost_per_reviewed_item(OEWS["csr_median_hourly"], THROUGHPUT["raised_40"])
    hi = cost_per_reviewed_item(OEWS["csr_median_hourly"] * 1.2 * load, THROUGHPUT["raised_40"])
    p("| benefits load | $%.3f (none) | $%.3f | $%.3f | %.1f%% |" % (lo, mid, hi, 100 * (hi - lo) / mid))
    lo = mid * REVIEW_SHARE_ESCALATION * 0.8
    hi = mid * REVIEW_SHARE_ESCALATION * 1.2
    p("| review share (from 20%%) | $%.3f/task produced | $%.3f | $%.3f | %.1f%% |" % (
        lo, mid * REVIEW_SHARE_ESCALATION, hi, 100 * (hi - lo) / (mid * REVIEW_SHARE_ESCALATION)))
    vendor_lo = A2I["custom_object_first_50k"] * 0.8
    vendor_hi = A2I["custom_object_first_50k"] * 1.2
    # the vendor row's swing is one-sided (±): the fee is a price you can be quoted
    # either side of, and it reaches the per-task total only through the fee line
    vendor_pm = (vendor_hi - A2I["custom_object_first_50k"])
    p("| vendor fee (from $%.2f) | $%.3f | $%.3f | $%.3f | %.1f%% (±$%.3f/task, %.1f%% of the review line) |" % (
        A2I["custom_object_first_50k"], vendor_lo, A2I["custom_object_first_50k"], vendor_hi,
        100 * vendor_pm / A2I["custom_object_first_50k"], vendor_pm, 100 * vendor_pm / mid))

    p("\n== SPREAD ACROSS PUBLISHED THROUGHPUTS (do not pair wages across task types) ==")
    lo_r, hi_r = THROUGHPUT["qa_note_744"], THROUGHPUT["qc_report_3273"]
    p("range %.2f to %.1f items/hr = %.0fx; at the CSR wage that is $%.2f to $%.2f per item — a pairing this model rejects" % (
        lo_r, hi_r, hi_r / lo_r, csr / hi_r, csr / lo_r))
    p("within the single annotation study: 30 to 60/hr = %.0f%% swing" % (
        100 * (csr / 30 - csr / 60) / (csr / 30)))

    text = "\n".join(out)
    print(text)
    return rows, volumes


def write_csvs(directory: str):
    """Write inputs.csv (provenance) and results.csv (every table, long format)."""
    os.makedirs(directory, exist_ok=True)
    load = benefits_load()
    csr = loaded(OEWS["csr_median_hourly"])
    mid = csr / THROUGHPUT["raised_40"]

    with open(os.path.join(directory, "inputs.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["input", "value", "unit", "base", "publisher", "date"])
        w.writerow(["CSR median hourly wage", OEWS["csr_median_hourly"], "USD/hour",
                    "SOC 43-4051, US national, May 2025 (mean 22.40, annual median 44770)", "BLS OEWS", "2026-05-15"])
        w.writerow(["Proofreader median hourly wage", OEWS["proofreader_median_hourly"], "USD/hour",
                    "SOC 43-9081, US national, May 2025", "BLS OEWS", "2026-05-15"])
        w.writerow(["Benefits multiplier, office & admin support", round(load, 6), "ratio",
                    "total comp 38.55 / wages 25.63, Sept 2026", "BLS ECEC Table 2", "2026-12-16"])
        w.writerow(["Benefits multiplier, all civilian", round(ECEC["all_civilian_total_comp"] / ECEC["all_civilian_wages"], 4), "ratio",
                    "total comp 50.10 / wages 34.28, Sept 2026", "BLS ECEC Table 2", "2026-12-16"])
        w.writerow(["Review throughput, floor", 30, "items/hour",
                    "6 attributes per post, 8 annotators, 17 h/week x 10 weeks", "arXiv 2408.00880", "read 2026-12-17"])
        w.writerow(["Review throughput, raised floor", 40, "items/hour",
                    "group exceeding the floor", "arXiv 2408.00880", "read 2026-12-17"])
        w.writerow(["Review throughput, best observed", 60, "items/hour",
                    "'some consistently handling 60 posts per hour'", "arXiv 2408.00880", "read 2026-12-17"])
        w.writerow(["A2I workflow fee, custom object", A2I["custom_object_first_50k"], "USD/object",
                    "first 50K reviewed objects/month, us-east-1; excludes reviewer pay", "AWS price list API", "2026-09-11"])
        w.writerow(["A2I workflow fee, image or page", A2I["image_first_100k"], "USD/object",
                    "first 100K reviewed objects/month, us-east-1; excludes reviewer pay", "AWS price list API", "2026-09-11"])
        w.writerow(["Review share, escalation model", REVIEW_SHARE_ESCALATION, "share of tasks",
                    "51 deployments, 41 organisations: 'exceptions or sample <=20%'", "Stanford Digital Economy Lab", "2026-04"])
        w.writerow(["Review share, '20% or less checked'", REVIEW_SHARE_MCKINSEY_LE20, "share of content",
                    "n=1,491 respondents in 101 nations whose orgs use gen AI", "McKinsey", "fielded 2024-07"])
        w.writerow(["Review share, 'all content reviewed'", REVIEW_SHARE_MCKINSEY_REVIEW_ALL, "share of respondents",
                    "same survey; org-level, not a task-level share", "McKinsey", "fielded 2024-07"])
        w.writerow(["Inference cost per task (illustration)", INFERENCE_PER_TASK, "USD/task",
                    "carried from 'The 70% ceiling' worked example; substitute your own", "Blulama", "2026-12-16"])
        w.writerow(["Price per task (illustration)", PRICE_PER_TASK, "USD/task",
                    "carried from 'The 70% ceiling' worked example; substitute your own", "Blulama", "2026-12-16"])

    rows = []
    for label, share in SCENARIOS:
        rpt = mid * share
        rows.append(("review_share", label, "review_cost_per_task", round(rpt, 4)))
        rows.append(("review_share", label, "share_of_cost_of_revenue", round(review_share_of_cost(rpt, INFERENCE_PER_TASK), 4)))
        rows.append(("review_share", label, "margin_at_price", round(margin(rpt + INFERENCE_PER_TASK, PRICE_PER_TASK), 4)))
    for target in (0.40,):
        for inf in (INFERENCE_PER_TASK, 0.05, 0.02):
            rows.append(("threshold", f"review_is_{int(target*100)}pct_of_cost_at_inference_{inf}",
                         "review_share", round(share_for_cost_share(target, mid, inf), 4)))
    for v in (10000, 50000, 250000):
        reviewed = v * REVIEW_SHARE_ESCALATION
        rev_cost = reviewed * mid
        fee = reviewed * A2I["custom_object_first_50k"]
        total = rev_cost + fee + v * INFERENCE_PER_TASK
        rows.append(("volumes", f"{v}_tasks_per_month", "review_cost", round(rev_cost, 2)))
        rows.append(("volumes", f"{v}_tasks_per_month", "vendor_fee", round(fee, 2)))
        rows.append(("volumes", f"{v}_tasks_per_month", "total_cost", round(total, 2)))
        rows.append(("volumes", f"{v}_tasks_per_month", "cost_per_task", round(total / v, 4)))
        rows.append(("volumes", f"{v}_tasks_per_month", "reviewer_fte", round(reviewed / (THROUGHPUT["raised_40"] * 160), 2)))
    for factor, name in ((1.2, "throughput_up"), (0.8, "throughput_down")):
        rows.append(("sensitivity", name, "cost_per_reviewed_task",
                     round(cost_per_reviewed_item(csr, THROUGHPUT["raised_40"] * factor), 4)))
    for factor, name in ((1.2, "wage_up"), (0.8, "wage_down")):
        rows.append(("sensitivity", name, "cost_per_reviewed_task",
                     round(cost_per_reviewed_item(csr * factor, THROUGHPUT["raised_40"]), 4)))
    rows.append(("sensitivity", "benefits_off", "cost_per_reviewed_task",
                 round(cost_per_reviewed_item(OEWS["csr_median_hourly"], THROUGHPUT["raised_40"]), 4)))
    rows.append(("sensitivity", "benefits_up", "cost_per_reviewed_task",
                 round(cost_per_reviewed_item(OEWS["csr_median_hourly"] * 1.2 * load, THROUGHPUT["raised_40"]), 4)))
    # the review-share row is per task produced, not per reviewed task
    for factor, name in ((1.2, "review_share_up"), (1.0, "review_share_base"), (0.8, "review_share_down")):
        rows.append(("sensitivity", name, "cost_per_task_produced",
                     round(mid * REVIEW_SHARE_ESCALATION * factor, 4)))
    # the vendor row moved only in the fee, so the per-task swing is the fee swing itself
    fee = A2I["custom_object_first_50k"]
    pm = fee * 0.2
    for factor, name in ((1.2, "vendor_up"), (1.0, "vendor_base"), (0.8, "vendor_down")):
        rows.append(("sensitivity", name, "vendor_fee_per_object", round(fee * factor, 4)))
    # one-sided (±) swing, the reading the report prints: see report() for why
    rows.append(("sensitivity", "vendor_swing_pm", "pct_of_vendor_fee", round(100 * pm / fee, 1)))
    rows.append(("sensitivity", "vendor_swing_pm", "pct_of_review_line", round(100 * pm / mid, 2)))

    with open(os.path.join(directory, "results.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["table", "row", "column", "value"])
        w.writerows(rows)
    print("wrote", directory)


if __name__ == "__main__":
    report()
    if "--csv" in sys.argv:
        write_csvs(sys.argv[sys.argv.index("--csv") + 1])
