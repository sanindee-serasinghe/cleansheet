# Phases 1 to 3, a walkthrough

This note is for reading the CleanSheet code slowly. It assumes you can write a Python function and you have seen a spreadsheet. It does not assume you have used pandas in a project.

The app is a Streamlit page. The decisions live in `modules/`, and those files do not import Streamlit. That split is the main design choice. A test can call `detect_duplicates(frame)` without starting a website.

## How the folders fit

| Path | What it does |
| --- | --- |
| `app.py` | Starts Streamlit, injects a little CSS, and picks a page. |
| `components/` | Sidebar, dashboard, explorer, quality report, charts, tables, placeholders. |
| `modules/file_handler.py` | Read a CSV. Return a new dataframe. |
| `modules/data_profiler.py` | Describe each column. |
| `modules/issue_detector.py` | Missing values, duplicates, formatting, types, bad emails. |
| `modules/outlier_detector.py` | IQR and z-score. |
| `modules/quality_report.py` | The 0-100 heuristic. |
| `sample_data/` | Two invented CSVs. |
| `tests/` | pytest. |

When a file loads, `components/dashboard.py` does this:

```python
st.session_state["original_df"] = loaded.dataframe.copy(deep=True)
```

Every later page receives that object and only reads it. Detectors return new objects (dataclasses and small tables). They do not assign `frame[column] = ...`.

## Phase 1: get a CSV onto the page

`load_csv_bytes` in `modules/file_handler.py` is the whole phase.

1. Reject a name that does not end in `.csv`.
2. Reject a file bigger than 50 MB, a zip workbook (those start with the bytes `PK`), and an empty file.
3. Decode the bytes.
4. If the text starts with `{` or `[`, say it looks like JSON.
5. `pd.read_csv` on an in-memory string.
6. If the parser fails, raise `FileLoadError` with a short sentence. The UI shows that sentence and not a traceback.
7. Return a `LoadedCSV`. The dataframe inside it is a copy.

### Why three encodings

We try UTF-8, then UTF-8-SIG, then Latin-1.

UTF-8 is the right default. A lot of files from Excel on Windows start with a BOM (the bytes `EF BB BF`). Plain UTF-8 decodes that file, but it leaves a hidden character on the first column name, so the column is no longer called `name`. UTF-8-SIG strips the BOM. We only use it when UTF-8 left that character behind, which is still "try UTF-8 first".

Latin-1 is last because it cannot fail. Every byte maps to some character. That is useful for a file that is genuinely Latin-1 (`Café` stored as the single byte `E9`). It is also a trap: a UTF-16 file will "load" as nonsense. The report records which encoding was used so you can see `latin-1` and be suspicious.

`read_csv` is asked to do the usual inference. We do not pass `dtype=str`. If every value in a column is a number, pandas stores a number. If one cell is the word `five`, the whole column stays text. That difference is itself a finding, and phase 3 reports it. Forcing every column to text would hide it.

### Empty versus header-only

A file of spaces is an error. A file that is only `name,age` and a newline is a valid table with 0 rows and 2 columns. The preview and the profile both have to survive that, which is why the tests include it.

### What the dashboard shows

Rows, columns, and `memory_usage(deep=True)`. The deep flag matters: without it, a column of Python strings is counted as a pointer, not as the text, and the number is a lie. The first 20 rows come from `preview_frame`, which returns `head(20).copy()` so a widget cannot alias the original.

## Phase 2: profile and charts

`profile_column` is a short recipe you will reuse a lot.

```python
missing = int(series.isna().sum())
present = series.dropna()
unique_count = int(present.nunique(dropna=True))
duplicate_count = int(present.duplicated().sum())
```

`isna` is true for `NaN` and for `None`. Empty fields in a CSV become missing. A cell that contains a space is not missing. It is a formatting problem, and phase 3 treats it that way.

`duplicated` on a column counts extra copies of a value. The first `Colombo` is not a duplicate. The second one is. High duplicate counts are normal for a city column. The explorer says that, instead of pretending every repeated category is a defect. Full-row duplicates are a different function, in phase 3.

For a numeric column, `present.describe()` gives count, mean, standard deviation, min, quartiles, and max in one call. The standard deviation in `describe` is the sample one (divide by n - 1). With a single number there is no sample standard deviation, so the profile stores `None` instead of `NaN`.

For a text column, `value_counts` sorts the spellings by frequency. The first index is the most common value. We do not run `value_counts` on numeric columns. The mean is the more useful summary there, and a "most frequent age" would clutter the table.

Charts live in `components/charts.py` and return Plotly figures.

* Missing percent is `frame.isna().mean() * 100`, one bar per column, including zeros. A zero is information.
* Histograms use `dropna()` so a missing age is not drawn as a bar. The original column is unchanged. `dropna` returns a new series.
* Category charts use `value_counts().head(10)` and skip columns with more than 20 distinct values. A name column of unique people is not a useful bar chart.
* The heatmap is `frame[columns].corr()` on numeric columns that vary. Pearson correlation needs at least two such columns. Text is not converted first. On the sales sample, `price` is still text, so the heatmap is absent. That is the correct picture of the file you actually loaded.

## Phase 3: detection

Each detector returns data. None of them call `drop`, `fillna`, `dropna` on the original, or `inplace=True`.

### Missing values

`detect_missing` walks columns and keeps those with `isna().sum() > 0`. The row indexes are there so the report can point at examples. An all-empty column is 100% missing. An empty dataframe has no columns to report.

### Duplicates

```python
extra = frame.duplicated(keep="first")
grouped = frame.duplicated(keep=False)
```

`keep="first"` marks the second, third, and later copies. That count is "how many rows a drop would remove". We do not drop them. `keep=False` marks every row that shares a full key with another row, including the first copy. The report shows both numbers, because "duplicate rows" is ambiguous and the score has to pick one definition. The score uses the extra copies.

`duplicated(subset=["email"])` does the same comparison on one column or several. An empty selection means "the user has not chosen yet", not "use every column". Passing `None` means the full row.

`groupby(..., dropna=False)` builds a few example groups for the page. The default in pandas is to drop groups whose key is missing, which would hide duplicate rows that contain a missing email. `dropna=False` keeps them.

### Formatting

Text columns only. For each cell:

* the normalised key is `strip`, collapse repeated spaces, then `casefold`
* `Colombo`, ` colombo `, and `COLOMBO` share the key `colombo`

A group is reported when the raw spellings differ, or when a spelling has a spacing problem. The suggested value is the most common cleaned spelling. If two spellings tie, a simple capitalised form (`Colombo`) wins over `COLOMBO` or `colombo`, and a remaining tie goes alphabetical. The suggestion is a column in a table. Nothing writes it back.

`casefold` is used instead of `lower` because it is the comparison form. We never need to display the key as a label. The suggested value is one of the real spellings, cleaned.

### Types

Only text columns. A column pandas already stored as `int64` or `float64` is not "numbers stored as text". The interesting case is the column that stayed as text.

`parse_number` strips a currency symbol, a currency code such as `USD`, thousands separators, and a trailing percent, then asks if the rest is a plain float. `12.50 USD` becomes 12.5. `five` becomes `None`. The original string is kept for the "offending values" list.

Rules of thumb, written as constants in the module:

* If at least 60% of the non-null values look like dates and parse with `to_datetime`, the column is dates stored as text. Date-like means the text matches a small set of shapes (`2024-01-15`, `02/03/2024`, `15 Feb 2024`). We do not ask `to_datetime` to interpret a bare number, because it will happily invent a date.
* If every remaining value parses as a number, the column is numbers stored as text.
* If at least half parse and some do not, it is a numeric column with stray text. `five` is the example on the sales file.

The thresholds are heuristics. A column of names that happens to contain one number is not flagged, because half the values do not parse. The page shows the values that failed and a sentence about the conversion. Phase 4 is where a person would accept it.

### Invalid emails

If the column name contains `email`, or at least half of the values contain `@`, we apply one regular expression:

```text
^[^@\s]+@[^@\s]+\.[^@\s]+$
```

`ada@example.com` passes. `not-an-email`, `bad@`, and `chathura@@example.com` fail. Missing emails are missing, not invalid. This is not an RFC parser. It will accept some nonsense and reject some rare valid addresses. It is a filter that catches the obvious broken cells in a column that claims to be email.

### Outliers

`column_skip_reason` explains a skip in one line.

* Not numeric, including booleans. In pandas a bool column is a numeric dtype. We opt out on purpose. True and False are not a distribution you want fences for.
* Fewer than five non-null values. Quartiles and a sample standard deviation are both jumpy there. Five is "a handful", and the constant is `MIN_NUMERIC_VALUES`.
* Constant. `nunique() < 2` or a standard deviation of 0.

IQR uses `quantile(0.25)` and `quantile(0.75)`. A value outside `Q1 - k * IQR` and `Q3 + k * IQR` is flagged. Default k is 1.5. If the IQR is 0 we skip, because the fences would sit on top of the repeated middle value and flag almost everything else.

Z-score uses NumPy:

```python
mean = float(np.mean(values))
std = float(np.std(values, ddof=1))
z = (series - mean) / std
```

`ddof=1` is the sample standard deviation, the same convention as pandas `describe`. Default threshold is 3. The fences shown in the table are `mean ± threshold * std`, so the IQR table and the z-score table have the same shape.

The explanation string is built next to the fences, from the actual Q1, Q3, mean, and standard deviation of that column. The page prints it. A reader should not have to trust a coloured cell.

### The quality score

`build_quality_report` calls the detectors. It does not reimplement them. The outlier term always calls `detect_outliers(method="iqr", threshold=1.5)`, even if the slider on the page is set to a z-score of 2. Otherwise the headline number would jump while you were still reading, and you would not know whether the data changed or the rule did.

The arithmetic is in the module docstring and in the README. Read the rates table on the page before you quote the score. A score of 85 from the unit test is exactly "half the cells are missing, and nothing else is wrong" because `30 * 0.5 = 15` and `100 - 15 = 85`.

## Why these choices

* **A copy in session state, not a global.** Streamlit reruns the script on every click. A global would be shared in confusing ways. Session state is per browser tab.
* **Dataclasses, not a pile of dicts.** The tests can read `report.extra_row_count` and a typo fails immediately.
* **Suggestions as text.** A function that both detects and fixes is hard to test and easy to fear. Returning "map these three spellings to Colombo" lets a later phase apply it once, on a copy, with a record.
* **No `inplace=True`.** It is easy to think it returns a new object. It often returns `None`, and it writes into the caller's frame. We do not use it.
* **Charts do not coerce types.** A histogram of a column that is secretly text would be a silent decision. The type tab is the place that says "this could be a float".
* **The score is allowed to be crude.** A precise model of data quality needs a purpose: "fit for this training set" is a different question from "fit for this invoice". The weights are published so the crudeness is visible.

## Pandas calls worth remembering

| Call | Used for |
| --- | --- |
| `read_csv` | Phase 1. Default inference. Parser errors become `FileLoadError`. |
| `isna` / `dropna` | Missing counts, and "work on the values that exist" without editing the column. |
| `nunique` | Distinct values, ignoring missing. |
| `duplicated` | Extra copies of a value, or of a row. `keep` changes who gets marked. |
| `describe` | min, max, mean, median, sample standard deviation. |
| `value_counts` | The most frequent category, and the category charts. |
| `quantile` | Q1 and Q3 for the IQR fences. |
| `corr` | The heatmap. Pairwise complete observations. |
| `to_datetime(..., errors="coerce")` | Which date-like strings actually parse. `NaT` means they did not. |
| `memory_usage(deep=True)` | The "size in memory" metric. |

## Suggested commits

If you were building this in public, these commits tell a story a reviewer can follow. The messages describe the behaviour, not the file list.

1. `chore: add the project skeleton, licence, and CI`
2. `feat: load CSVs with an encoding fallback and friendly errors`
3. `feat: profile columns without editing the frame`
4. `feat: flag missing values, duplicates, formatting, and types`
5. `feat: flag IQR and z-score outliers`
6. `feat: add the heuristic quality score and the Streamlit pages`
7. `docs: explain the score, the samples, and how to run the tests`

Each commit should leave `pytest` green. The detectors landed before the pages so the tests never needed a browser until the last feature commit.

## Interview questions

### 1. Why keep the original dataframe immutable?

Because a cleaning tool that edits as it explores cannot show you what the file contained. Every number on the page would depend on the order of the clicks. We store one deep copy in the session and pass it to pure functions. A test copies the frame, runs every detector, and asserts the frame is unchanged. The repair step, when it exists, should write a new object and keep this one.

### 2. Why try UTF-8 before Latin-1, and what is the catch?

UTF-8 fails on bytes that are not UTF-8, which is what you want. Latin-1 accepts every byte, so it cannot tell a Latin-1 file from a UTF-16 file or from random binary that happened to parse as one column. It is a last resort, and the UI shows the encoding that was used. The BOM case is separate: UTF-8 decodes it but leaves a character in the header, so we re-read with UTF-8-SIG.

### 3. What is the difference between `duplicated()` and `duplicated(keep=False)`?

`duplicated()` is `keep="first"`. It marks only the extra copies. Two identical rows produce one `True`. `keep=False` marks both rows, because both of them participate in the duplication. CleanSheet shows both counts and uses the extra-copy count in the score, since that is the number a later drop would remove. We still do not drop.

### 4. How do you find numbers stored as text without converting the column?

Read the column pandas actually stored. If it is already numeric, there is nothing to find. If it is text, try to parse each non-null value with a function that allows a currency mark and a thousands separator, and count the successes. Do not assign the parsed floats back. If every value parses, suggest a conversion and show the cleaned examples (`12.50 USD -> 12.5`). If only some parse, list the failures (`five`) as stray text. The threshold (half the values) stops a name column with one stray digit from being called numeric.

### 5. Explain the IQR fences. Why skip a constant column?

Sort the non-null numbers and take the 25th and 75th percentiles. The gap between them is the IQR. Multiply that gap by k (default 1.5) and step that far below Q1 and above Q3. Points outside are flagged. A constant column has IQR 0 and standard deviation 0. The fences would be the constant itself, and every other rule would also be meaningless. We skip it and say why.

### 6. Why can a z-score miss an outlier that IQR catches?

The z-score uses the mean and the standard deviation, and those include the outlier. A single huge value pulls the mean toward it and inflates the standard deviation, so its own z-score can fall back under 3. The IQR fences are computed from the middle half, which often does not include that point, so they stay put. The reverse also happens: a heavy but genuine tail can cross a z-score threshold. That is why the page names the method and lets you change the threshold, and why the score does not switch methods underneath you.

### 7. Walk through the quality score. Why is it not a model metric?

Start at 100. Subtract `weight * rate` for missing cells, extra duplicate rows, columns with formatting issues, columns with type issues, and the share of suitable numeric cells that the IQR rule flags. Weights are 30, 25, 15, 20, and 10. Clamp to 0-100. A file with half its cells missing and no other problems scores 85, because only the missing term fires and `30 * 0.5 = 15`. It is not a model metric because it has no target. It does not know whether a missing value was optional, whether a duplicate is a repeated measurement you wanted, or whether an outlier is the event you are studying. Quoting it as "data quality = 85, therefore the model is fine" would be a mistake. It is a checklist with the arithmetic showing.

### 8. How do you test a detector that must not change its input?

Build a small frame whose right answer you can compute by hand. Deep-copy it. Call the detector. Assert the count, the offending value, and the suggested label. Then `assert_frame_equal` against the copy. Do that for the empty frame, a column of all missing values, a frame with no missing values, a frame with no numeric columns, and a frame with three rows. Those are the cases that throw `ZeroDivisionError` or that make a quartile look more certain than it is. Keep Streamlit out of the module so this test does not need a browser. Use one headless app test on top, to prove the pages still render.
