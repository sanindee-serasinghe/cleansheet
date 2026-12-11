# CleanSheet

CleanSheet is a local data cleaning studio. You load a CSV, see what is wrong, and apply a fix only after a preview. The original upload is never edited.

The upload stays in the Streamlit session on your machine. It is not written to disk, and it is not sent anywhere. Closing the tab drops it. Cleaning runs on a separate working copy, built by replaying an ordered list of steps from that original.

This is a portfolio project by Sanindee Serasinghe. Phases 1 to 6 are in this repository: load and profile, detect issues, clean with a preview, compare and export, and the tests and notes that go with them.

![Data Quality Report for the customers sample](docs/screenshots/quality-report-customers.png)

## The problem

Most cleaning tools either hide what they changed, or they jump straight to imputing and dropping rows. That is a bad habit. A missing age, a second copy of a customer, `Colombo` spelled three ways, and a price stored as `12.50 USD` are different problems. Some of them should be fixed. Some of them are real. The person looking at the file should see the evidence first.

CleanSheet separates detection from repair.

* Detection flags an issue and, where it can, suggests a mapping or a conversion.
* The original dataframe is stored once, in `st.session_state`, and nothing assigns back into it.
* A cleaning step is a record. The working copy is that list replayed onto a copy of the original.
* Every step shows the rows and cells it would change, and a before/after sample, before Apply.
* Undo drops the last record and replays. Reset replays an empty list.

## Features

| Area | Status |
| --- | --- |
| CSV upload, encoding fallback, friendly parse errors, file facts, 20-row preview | Done (phase 1) |
| Per-column profile and Plotly charts | Done (phase 2) |
| Data Quality Report and the heuristic 0-100 score | Done (phase 2) |
| Missing values, duplicates, formatting, types, outliers, invalid emails | Done (phase 3) |
| Cleaning Studio: preview, apply, undo, and reset | Done (phase 4) |
| Before/after comparison, audit log, and downloads | Done (phase 5) |
| Tests for the cleaners, the pipeline, and formula-safe CSV export | Done (phase 6) |

Sample files:

* `sample_data/customers.csv` has names, emails, ages, locations, income, and registration dates. It includes missing values, duplicate rows, inconsistent locations, invalid emails, a bad date, and outliers.
* `sample_data/sales.csv` has product, category, quantity, price, sales date, and customer id. It includes spacing and case variants, missing values, duplicate rows, prices such as `12.50 USD`, and quantities such as `five`.

Both files are synthetic. The people and the sales are invented.

## Stack

Everything is Python 3.11 or 3.12. There is no React app, no API server, no database, and no cloud project.

| Library | Why it is here |
| --- | --- |
| [Streamlit](https://streamlit.io/) | The interface. Upload, sidebar, tables, and charts without a separate frontend. |
| [pandas](https://pandas.pydata.org/) | Tables, `read_csv`, missing values, duplicates, `describe`, string methods, `to_numeric`, `to_datetime`, `clip`, and quantiles. |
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
  ui --> pipe["cleaning_pipeline"]
  pipe --> clean["missing, duplicates, text, convert, outliers"]
  pipe --> ex["exporters"]
  qr --> id
  qr --> od
  clean --> od
```

`modules/` is pure functions. None of those files import Streamlit. `app.py` and `components/` are the interface.

Pages beyond the dashboard live in their own files so `app.py` stays a router: explorer, quality report, cleaning studio, and export. Shared step types live in `modules/cleaning_common.py`. Export formatting lives in `modules/exporters.py`. The dashboard is the only place that replaces `original_df`. Loading a new file also clears the step list.

Session keys:

* `original_df` is a deep copy of the parsed table. Pages do not assign into it.
* `operations` is the ordered list of applied steps. The working copy is `replay(original_df, operations)`.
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
3. Open **Data Explorer**. Read the profile and the chart tabs. Text is not coerced so a chart can draw.
4. Open **Data Quality Report**. Read the score and the formula. The score always uses IQR with k = 1.5, so switching the outlier chart does not move it. This page still does not delete anything.
5. Open **Cleaning Studio**. Choose **Duplicates**, **Full row**, and **Preview impact**. The extra copies of Amal Perera are listed. Click **Apply this step**. The original row count on the left does not change. The working row count does.
6. On **Missing**, select `age`, choose **Fill with median**, preview, and apply. The preview shows the blank age and the median that would replace it.
7. On **Text**, select `location`, choose **Strip spaces**, preview, and apply. ` colombo ` loses its padding. Case is unchanged until you choose a case step or a mapping.
8. Open **Export**. Compare rows, missing cells, duplicate rows, and the heuristic score. Read the audit log. Download the cleaned CSV, the quality report (Markdown and JSON), and the audit log (CSV and JSON). The names look like `customers_cleaned_YYYYMMDD.csv`.
9. Click **Undo last step** or **Reset to original**. The working copy is rebuilt from the upload.
10. Load **sales**. On **Types**, convert `quantity` to float. `five` is listed as a failure. Apply only if you accept that cell becoming missing. `12.50 USD` is also a failure: currency text is not stripped during conversion.
11. Close the tab. The upload and the working copy are gone.

## Screenshots

The shot above is the Data Quality Report with `customers.csv` loaded.

![Cleaning Studio preview before apply](docs/screenshots/cleaning-studio-preview.png)

![Original and cleaned comparison](docs/screenshots/before-after-comparison.png)

![Export downloads and audit log](docs/screenshots/export-page.png)

The three later shots are the customers sample after previewing or applying steps in the running app. They live in `docs/screenshots/`.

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
* mean, median, mode, and custom fills, and dropping rows that are missing a selected value
* duplicate removal for a full row and for a subset of columns
* strip, case, and a reviewed category mapping
* integer, float, and datetime conversion, including the values that fail
* outlier removal (IQR and z-score) and percentile capping
* replay, undo, and reset against an unchanged original
* audit-log fields, export content that matches the applied step, and the CSV formula prefix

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

Flagging a point does not mean it is an error. An income that is genuinely large is still an outlier under this rule. The quality report never deletes it. Removal and capping live in the Cleaning Studio, and only after a preview.

### Missing values

* **Drop rows** when any selected column is missing. Use it when the row cannot be used without that field. Do not use it when the absence is information, or when you would throw away most of the table.
* **Mean** for a numeric column that is roughly symmetric. Outliers pull the mean, and an integer column becomes float because the mean is often not a whole number.
* **Median** when the column is skewed or has outliers. The fill is the middle value, so one huge number does not set it.
* **Mode** for categories, and for codes where the most common label is a fair stand-in. If several values tie, pandas sorts them and this step uses the first.
* **Custom** for a sentinel you choose (`Unknown`, `0`). A numeric column rejects a fill that is not a number.

### Duplicates

`drop_duplicates(keep="first")` removes later copies and keeps the earliest row. That matches the phase 3 "extra copies" count. A subset uses the same rule on the columns you pick. The preview is the rows that would be removed.

### Text and types

Strip, lower, upper, and title case use pandas string methods and leave missing cells missing. A mapping changes only the pairs you edit.

Conversion uses `to_numeric` and `to_datetime` with `errors="coerce"`, then lists every original value that became missing. Integers use nullable `Int64`. `1.5` is a failure, not a silent `1`. Applying the step is what writes those failures as missing. Currency suffixes are not parsed, so `12.50 USD` stays a failure until you clean the text.

### Outlier treatment

Removal uses the phase 3 detectors with fixed settings: IQR k = 1.5, or a z-score of 3. A row goes only if you apply the step. Columns that are too small, constant, or not numeric are skipped and named.

Capping is Winsorisation. `quantile` sets the bounds from the non-missing values, and `clip` pulls the extremes in. The row stays. Default bounds are the 5th and 95th percentiles. You choose them.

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
* Date detection and datetime conversion both use `to_datetime`. `03/04/2024` is ambiguous. The note tells you to confirm the day-month order before you apply.
* Variant labels are grouped by strip, collapsed whitespace, and casefold. `Colombo 7` and `Colombo` stay different. The mapping editor shows up to 80 distinct values.
* Outliers are univariate. A row can be odd in two columns at once and still look fine in each one. Removal uses that same univariate rule.
* The quality score punishes a column of genuine outliers the same way it punishes a broken sensor. Cleaning does not change how the score is calculated.
* Currency text such as `12.50 USD` is not parsed as a number. Convert it only after the text is cleaned, or accept the failure as missing.
* The working copy is replayed from the original on each interaction. That is simple and exact. It is not aimed at multi-million-row files.
* CSV formula protection prefixes text cells that start with `=`, `+`, `-`, `@`, tab, or a carriage return. A numeric column is written as a number, so `-12.5` is not prefixed. A text cell that happens to be `-12.5` is prefixed, because a spreadsheet would still see the leading minus. JSON downloads are not prefixed.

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

* A date-order control, so `03/04/2024` is not left to the parser's guess.
* A way to mark a flagged outlier as accepted so the score can ignore it.
* Currency parsing as its own reviewed step, instead of a failed float conversion.
* Multivariate outliers, and a working copy that does not replay the whole list on every click for very large files.

## Suggested commits

The history of this repository is the set of commits on `main`. If you were rebuilding the cleaning half, a readable sequence is:

1. `feat: add reviewed cleaning steps and a replayable pipeline`
2. `feat: replace the cleaning and export placeholders`
3. `test: cover cleaning, replay, undo, and formula-safe exports`
4. `docs: finish the README, learning notes, and screenshots`

## Licence

MIT. See `LICENSE`.
