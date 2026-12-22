# Human review cost per AI task

[![reproduce](https://github.com/edlvnet/human-review-cost/actions/workflows/reproduce.yml/badge.svg)](https://github.com/edlvnet/human-review-cost/actions/workflows/reproduce.yml)

The model behind *Human review costs $0.81 a task. Your business case does not have it.*

It computes two lines of arithmetic and everything in the article follows from them:

```
review cost per reviewed task  = fully loaded reviewer cost per hour / items reviewed per hour
review cost per task produced  = review cost per reviewed task x share of tasks sent to a human
```

## Run it

No dependencies beyond the Python 3 standard library.

```
python3 model.py           # prints every table the article shows
python3 test_override.py   # edits an input, reruns, restores it: proves the model responds
```

`model.py` reads `inputs.csv`, which carries one row per input with the value, the basis it is measured on, and the publisher and date behind it. Change a row, rerun, and the tables move.

## Files

| File | What it is |
| --- | --- |
| `model.py` | the model, standard library only |
| `inputs.csv` | every input with its source, basis and date |
| `results.csv` | generated output, one row per scenario |
| `test_override.py` | proves an input change moves the result, then restores the file |
| `check_draft.py` | compares the article's printed figures against fresh output; needs the article text beside it |
| `METHODOLOGY.md` | how each input was chosen, and what the model does not claim |

## What it does not claim

The 20% review share is a scenario drawn from a workbook definition, not a measured distribution. The wage is the closest occupation on the BLS taxonomy, not an AI reviewer, which does not exist on it. Throughput comes from one annotation study. Error cost is outside the model.

## Licence

MIT. See `LICENSE`.
