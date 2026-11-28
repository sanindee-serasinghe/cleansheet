# CleanSheet

CleanSheet is a local data cleaning studio. You load a CSV, and it profiles the table, draws the charts, and flags the problems. It does not change a single cell.

The original upload stays in the Streamlit session on your machine. It is not written to disk, and it is not sent anywhere. Closing the tab drops it.

This repository is phases 1, 2, and 3 of a portfolio project by Sanindee Serasinghe. Applying fixes (phase 4) and exporting a cleaned file (phase 5) are not built yet. The sidebar still has those pages, so the shape of the app is visible, and both of them say so.

![Data Quality Report for the customers sample](docs/screenshots/quality-report-customers.png)

## The problem

Most cleaning tools either hide what they changed, or they jump straight to imputing and dropping rows. That is a bad habit. A missing age, a second copy of a customer, `Colombo` spelled three ways, and a price stored as `12.50 USD` are different problems. Some of them should be fixed. Some of them are real. The person looking at the file should see the evidence first.

CleanSheet separates detection from repair.

* Detection flags an issue and, where it can, suggests a mapping or a conversion.
* The original dataframe is stored once, in `st.session_state`, and the detectors only read it.
* Nothing is imputed, dropped, recoded, or converted in these three phases.

## Features

| Area | Status |
| --- | --- |
| CSV upload, encoding fallback, friendly parse errors, file facts, 20-row preview | Done (phase 1) |
| Per-column profile and Plotly charts | Done (phase 2) |
| Data Quality Report and the heuristic 0-100 score | Done (phase 2) |
| Missing values, full and subset duplicates, formatting, types, outliers, invalid emails | Done (phase 3) |
| Cleaning Studio: apply a reviewed fix and keep a changelog | Coming in phase 4 |
| Export: download the result | Coming in phase 5 |

Sample files:

* `sample_data/customers.csv` has names, emails, ages, locations, income, and registration dates. It includes missing values, duplicate rows, inconsistent locations, invalid emails, a bad date, and outliers.
* `sample_data/sales.csv` has product, category, quantity, price, sales date, and customer id. It includes spacing and case variants, missing values, duplicate rows, prices such as `12.50 USD`, and quantities such as `five`.

Both files are synthetic. The people and the sales are invented.

## Stack

Everything is Python 3.11 or 3.12. There is no React app, no API server, no database, and no cloud project.

| Library | Why it is here |
| --- | --- |
| [Streamlit](https://streamlit.io/) | The interface. Upload, sidebar, tables, and charts without a separate frontend. |
| [pandas](https://pandas.pydata.org/) | Tables, `read_csv`, missing values, duplicates, `describe`, `value_counts`, and quantiles. |
| [NumPy](https://numpy.org/) | The z-score uses the sample mean and sample standard deviation. Pinned to 2.4.6 because NumPy 2.5 requires Python 3.12, and CI also runs 3.11. |
| [Plotly](https://plotly.com/python/) | Missing-value bars, histograms, category bars, a correlation heatmap, and the score gauge. |
| [pytest](https://docs.pytest.org/) | Tests for the detectors. The logic does not import Streamlit, so the tests do not need a browser. |
| [Ruff](https://docs.astral.sh/ruff/) | Lint and format checks in CI. |

Pins are in `requirements.txt` and in `pyproject.toml`.

## Architecture

```mermaid
flowchart LR
  app["app.py"] --> ui["components"]
  ui --> fh["file_handler"]
  ui --> pr["data_profiler"]
  ui --> id["issue_detector"]
  ui --> od["outlier_detector"]
  ui --> qr["quality_report"]
  qr --> id
  qr --> od
```

`modules/` is pure functions. None of those files import Streamlit. `app.py` and `components/` are the interface: they read session state and render tables and charts.

The requested layout is all here. A few extra view files keep `app.py` as a router:

* `components/explorer.py`, `components/quality_page.py`, and `components/placeholders.py` are the other pages.
* `components/state` was not added. The dashboard is the only place that writes the original dataframe into the session.

That split is the one structural change worth knowing about. The detectors did not move into the UI to make the pages shorter.

Session keys, set only when a file loads:

* `original_df` is a deep copy of the parsed table. Pages do not assign into it.
* `filename`, `encoding`, `file_size_bytes`, `memory_bytes` describe that load.

## Install and run

Use a virtual environment. The commands assume Python 3.11 or 3.12.

### Windows

```bat
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
streamlit run app.py
```

`pip install -r requirements.txt` installs the app without pytest and ruff. Add `pytest==9.2.0` and `ruff==0.17.6` if you want the checks and you are not using the `dev` extra.

### macOS and Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
streamlit run app.py
```

Then open the local URL Streamlit prints (usually `http://localhost:8501`). Usage stats are off in `.streamlit/config.toml`.

## Example workflow

1. Start the app and stay on **Dashboard**.
2. Click **Load customers sample**. The page shows the file name, row count, column count, size in memory, dtypes, and the first 20 rows.
3. Open **Data Explorer**. Read the profile: missing percent, unique count, duplicate count, numeric summaries, and the most frequent category. Open the chart tabs.
4. Open **Data Quality Report**. Read the score, then the formula under **How the penalty is weighted**. Check location variants, invalid emails, and the age and income outliers. Switch the outlier method between IQR and z-score. The score does not move, because it always uses IQR with k = 1.5.
5. On **Duplicates**, pick `email` or `name` and compare that with the full-row count. No row is removed.
6. Go back to the dashboard and load **sales**. Quantity and price stay as text, because values such as `five` and `12.50 USD` are not numbers yet. The type tab lists them and a suggested conversion. The distribution charts stay empty on purpose: CleanSheet will not quietly coerce the column so that a chart can draw.
7. Open **Cleaning Studio** and **Export**. Both say they are later phases.
8. Close the tab. The upload is gone.

## Screenshots

The shot above is the Data Quality Report with `customers.csv` loaded. It is saved at `docs/screenshots/quality-report-customers.png`.

## Testing

```bash
ruff check .
ruff format --check .
pytest
```

CI runs the same ruff checks, and pytest on Python 3.11 and 3.12. The suite covers:

* empty files, a bad UTF-8 file that falls back to Latin-1, a BOM, and malformed CSVs
* profiles, including an empty frame, an all-empty column, no missing values, no numeric columns, and a one-row frame
* missing values and duplicates, including a user-selected subset
* spacing, mixed case, and variant labels
* numbers stored as text, stray text, and dates stored as text
* IQR and z-score, including the thresholds, constant columns, and tiny columns
* the quality score on a clean frame and on frames with one known penalty

A headless Streamlit test loads both samples and opens every page.

## Statistical reasoning

### IQR

For a numeric column with at least five non-null values, and with some variation:

* Q1 is the 25th percentile and Q3 is the 75th, using pandas' default linear quantile.
* IQR = Q3 - Q1.
* A value is flagged when it is below Q1 - k * IQR or above Q3 + k * IQR.
* The default k is 1.5, the usual Tukey fence. The slider can move k.

The fences are computed from the middle half of the data. A single huge value does not drag Q1 and Q3 with it, which is why this is the default. If the IQR is 0, the middle half is a single number and the fences would collapse, so the column is skipped. Constant columns are skipped for the same reason. Boolean columns are not treated as numeric.

### Z-score

For the same kind of column:

* mean and sample standard deviation (`ddof=1`, NumPy's sample standard deviation)
* z = (x - mean) / standard deviation
* a value is flagged when the absolute z-score is greater than the threshold
* the default threshold is 3

The mean and the standard deviation include the extreme points. One enormous value inflates the standard deviation and can pull its own z-score back under the threshold, and it can hide milder outliers next to it. That is the reason the report explains the method next to the table, and the reason IQR stays the default. The threshold is a slider, not a law of nature. With a handful of rows the sample standard deviation is noisy, which is why columns under five non-null values are skipped.

Flagging a point does not mean it is an error. An income that is genuinely large is still an outlier under this rule. The page never deletes it.

### Quality score

The score starts at 100. Each problem contributes a rate between 0 and 1, multiplied by a weight. The weights sum to 100.

```
score = clamp(100 - (
    30 * missing_rate
  + 25 * duplicate_rate
  + 15 * formatting_rate
  + 20 * type_rate
  + 10 * outlier_rate
), 0, 100)
```

| Rate | Definition |
| --- | --- |
| missing_rate | missing cells / (rows * columns) |
| duplicate_rate | extra full-row copies / rows. The first copy is not counted. |
| formatting_rate | columns with a spacing or variant-label issue / columns |
| type_rate | columns with a type inconsistency / columns |
| outlier_rate | IQR outliers at k = 1.5 / non-null values in suitable numeric columns |

If a denominator is 0, that rate is 0. There is nothing of that kind to penalise, including an empty file, which scores 100 and says so. The displayed score is rounded to one decimal.

The weights are a product choice, written down so they can be argued with. Missing values and duplicate rows change counts and joins, so they cost the most. A type problem can make an aggregation silently wrong. Formatting is usually recoverable. Outliers are often real measurements, so they cost the least.

This is a heuristic. It is not a p-value, not a probability that the table is "valid", and not a feature you should feed to a model as a label. Two files can score 80 for completely different reasons. Read the counts.

The formula is repeated on the Data Quality Report page, in `modules/quality_report.py`, and in `docs/learning/phases-01-03.md`.

## Limitations

* Comma-separated files only. A semicolon file is rejected rather than guessed.
* Encodings tried, in order: UTF-8, UTF-8 with a BOM, then Latin-1. Latin-1 never fails, so a file that is actually a different encoding can load as the wrong characters without an error.
* Files over 50 MB are rejected. The whole table is in memory.
* Pandas renames a repeated header (`age`, `age.1`). CleanSheet does not try to guess which name you meant.
* Email checks use a simple pattern, not a full address parser.
* Date detection uses a hint plus `to_datetime`. `03/04/2024` is ambiguous. The suggestion tells you to confirm the day-month order. Nothing is converted.
* Variant labels are grouped by strip, collapsed whitespace, and casefold. `Colombo 7` and `Colombo` stay different, which is what you want. The suggested spelling is the most common cleaned form, for review only.
* Outliers are univariate. A row can be odd in two columns at once and still look fine in each one.
* The quality score punishes a column of genuine outliers the same way it punishes a broken sensor.
* Phases 4 and 5 are not implemented. There is no undo stack yet, because nothing is edited.

## Privacy

Uploaded data stays in the local session. CleanSheet does not add a database, a telemetry call, or an upload endpoint. Streamlit usage stats are disabled. Do not commit real customer files. The samples are synthetic.

## CI and security

GitHub Actions, with permissions limited to what each workflow needs and with actions pinned to commit SHAs:

* `.github/workflows/ci.yml` runs ruff (check and format check) and pytest on Python 3.11 and 3.12
* `.github/workflows/codeql.yml` analyses Python and GitHub Actions
* `.github/workflows/gitleaks.yml` scans history for secrets
* `.github/dependabot.yml` updates pip and GitHub Actions weekly

See `SECURITY.md` for how to report a vulnerability.

## Future work

* Phase 4, Cleaning Studio: apply one reviewed suggestion at a time, keep the original, and record what changed.
* Phase 5, Export: download the working table and that record.
* Clearer date-order review, and a way to mark a flagged outlier as accepted so the score can ignore it.
* Still no silent fixes.

## Licence

MIT. See `LICENSE`.
