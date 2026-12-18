# The review-cost model — methodology

Companion to the Blulama article *The hidden 40%: what human review really costs per AI task*
(https://blulama.com/human-review-cost-per-ai-task/).

One question: **what does a human reviewer add to the cost of producing an AI task?**
Every input is published, carries a publisher and a read date, and lives in `inputs.csv`.
Every derived figure is computed in `model.py` — none is typed into the article by hand.

Run it:

```
python3 model.py                # the full report, as markdown tables
python3 model.py --csv out/     # the same, plus inputs.csv and results.csv
```

No dependencies. Python 3.8+.

---

## The two formulas

```
review cost per reviewed task = fully loaded reviewer cost per hour ÷ items reviewed per hour
review cost per task produced  = that × share of tasks sent to a human
```

Everything else is a view onto those two lines.

## 1. The labour base

**Wage.** BLS OEWS, May 2025 (released 2026-05-15), US national, hourly median:

| Occupation (SOC) | Median | Mean | Annual median |
|---|---|---|---|
| Customer Service Representatives (43-4051) | $21.53 | $22.40 | $44,770 |
| Proofreaders and Copy Markers (43-9081) | $24.58 | — | $51,120 |

There is no "AI reviewer" occupation in the OEWS taxonomy. Customer service representatives
are the closest high-volume review job, and the model uses them as the default base. This is a
**proxy**, and the article says so.

**Benefits load.** BLS ECEC, September 2026 (released 2026-12-16), Table 2, per hour worked:

```
office and administrative support: 38.55 total compensation ÷ 25.63 wages = 1.5041
all civilian workers:              50.10 total compensation ÷ 34.28 wages = 1.4615
```

The multiplier is applied to the wage to get a fully loaded hourly cost:

```
CSR:          21.53 × 1.5041 = $32.38/hour   ($10.85 of it benefits)
Proofreader:  24.58 × 1.5041 = $36.97/hour
```

ECEC total compensation is per hour *worked*, so it already absorbs paid leave — do not
annualise on 2,080 hours and then apply the multiplier again.

## 2. Throughput

From Schmergal Under et al., *Annotator in the Loop* (arXiv 2408.00880v1), where two groups of
four annotators labelled 6 attributes per post, 17 hours a week for 10 weeks:

- **30 posts/hour** — the minimum the study set from pilot data
- **40 posts/hour** — the raised floor, for the group that sustained more than it ($18/hour
  instead of $15/hour)
- **60 posts/hour** — "some consistently handling 60 posts per hour"

The model uses these three as low / mid / high. They are one task type, one study, one wage —
which is why the article refuses to mix them with throughputs measured on other work:

| Source | items/hour | Task |
|---|---|---|
| PMC13626751 | 7.44 | 13-item rubric audit of a clinical note (8.06 min mean) |
| Academic Radiology (2026) | 70.6 | expert over-read of an ultrasound report (51.0 s) |
| Academic Radiology (2026) | 327.3 | the same review with a GPT-4o pre-screen (11.0 s) |
| Sorokin & Forsyth (2008) | >300 | MTurk binary image labels |

Pairing any of those with the customer-service wage would misprice the task: a clinician's
minute is not a customer-service minute. The 7.44-to-327 spread (44×) is reported in the
article as the reason a single number does not exist, not as a range to take an average from.

## 3. The vendor fee

Amazon Augmented AI, official price list API, offer `AmazonA2I`, us-east-1, price-list
publication date **2026-09-11** (`USE1-A2ICustom`, `USE1-A2IRek-CM-Img`, `USE1-A2ITextract-AD-Form`):

| Tier | Custom object | Image | Document page |
|---|---|---|---|
| first 50K objects/month (100K for image/page) | $0.08 | $0.03 | $0.03 |
| next tier | $0.04 (50K–1M) | $0.02 (>100K) | $0.02 (>100K) |
| above 1M | $0.02 | — | — |

This is a **workflow fee**, not a labour cost. AWS's pricing page adds reviewer pay as a
separate line in its own worked example — "$0.012 reviewer payment per page × 3 reviewers per
page" — which is why the model never treats $0.03–$0.08 as the cost of human review.

## 4. Review share

No publisher states what fraction of *AI tasks* get human review. Two published proxies exist,
and neither measures a task population:

- **McKinsey**, *The state of AI* (published March 2025, fielded 16–31 July 2024, n=1,491 in 101
  nations): 27% of respondents whose organisations use gen AI say employees review **all**
  generated content before use; a similar share say **20% or less** is checked. Organisation-
  level self-report.
- **Pereira, Graylin & Brynjolfsson**, *The Enterprise AI Playbook* (Stanford Digital Economy
  Lab, April 2026, 51 deployments at 41 organisations): the **escalation** model is defined as
  "AI handles 80%+ autonomously; humans review only exceptions or sample ≤20%". A model
  definition applied to a sample selected toward success.

The model therefore treats review share as a **scenario** (20% / 50% / 100%), never as a
measurement. The 50% row is this model's own middle bracket.

## 5. The review line as a share of cost of revenue

```
share of cost of revenue = review cost per produced task ÷ (review cost per produced task + inference cost per task)
```

With inference at $0.15/task (see below) and a reviewed task costing $0.810, review reaches
**40% of cost of revenue at a 12.4% review share**. Solving for the share *r* at which review is
a fraction *t* of cost of revenue:

```
r = (t × inference) / (review_per_reviewed_task × (1 − t))
```

Cheaper inference moves the threshold down, not up: at $0.05/task it is 4.1%; at $0.02/task it
is 1.6%. That is the article's "the cheaper your inference, the more the review line dominates".

## 6. Price and inference inputs

$0.50 price per task and $0.15 inference cost per task are **illustrations carried over from
the earlier piece** *The 70% ceiling* (https://blulama.com/ai-gross-margin-ceiling/), so the two
articles can be read against each other. They are not market rates. Substitute your own in
`model.py` (`INFERENCE_PER_TASK`, `PRICE_PER_TASK`); the shape of every result holds.

## 7. Costs the model prices separately

| Cost | Formula | Result |
|---|---|---|
| Reviewer training | 3 × 1.5 h sessions + 2.5 h practice, plus 1.125 trainer h per annotator | $263 per reviewer, $0.039 per reviewed task over a 170-hour engagement |
| Weekly calibration | 1 hour of reviewer time = 40 items of capacity | $32.38 per reviewer-week |
| Sampling QA | audit 10% of reviewer output | +$0.081 per reviewed task |
| Second reviewer | one extra review on high-risk tasks | +$0.81 per task |
| Queue latency | reviewer clears 320 items per 8-hour day | ~12 h median / ~24 h p95 wait for a once-daily batch |

Training hours come from arXiv 2408.00880; queue arithmetic is Little's law applied to the
review rate, and is labelled as arithmetic rather than measurement in the article.

## 8. What the model does not do

- It does not estimate the cost of an error (a misroute or a false accept). That depends on
  your reassignment time, which is not published anywhere.
- It does not use the widest published throughput range to produce a headline figure, because
  the underlying tasks and wages differ.
- It does not measure your throughput. One reviewer, one afternoon, and `inputs.csv` is yours.
