# Phases 4 to 6, a walkthrough

Phases 1 to 3 only look. These three phases are where a change can happen, and only after you have seen it.

The rule did not change. `original_df` in the session is the upload. No cleaning function assigns into the frame you pass in. Each one copies, edits the copy, and returns it. The session stores the steps, not a second "real" table. The working copy is that list, replayed from the upload, every time.

## The new files

| File | What it does |
| --- | --- |
| `modules/cleaning_common.py` | `CleaningError`, the step spec, and helpers for "did this cell change?" |
| `modules/missing_values.py` | Drop rows, or fill with mean, median, mode, or a custom value. |
| `modules/duplicate_handler.py` | `drop_duplicates(keep="first")` on the whole row or on a subset. |
| `modules/text_cleaner.py` | Strip, case, and a mapping you edit. |
| `modules/data_converter.py` | int, float, text, datetime, with the failures listed. |
| `modules/outlier_treatment.py` | Remove flagged rows, or cap them with `clip`. |
| `modules/cleaning_pipeline.py` | Turn a spec into a function call. Replay, undo, reset. |
| `modules/exporters.py` | CSV, Markdown, JSON, and the formula prefix. |
| `components/cleaning_page.py` | Preview, then Apply. |
| `components/export_page.py` | Before/after, the log, the downloads. |

`modules/outlier_detector.py` gained `full_outlier_mask`. The report still caps the example list at 200 rows. Removal cannot use that capped list, or a file with 201 outliers would silently keep one. The mask is the full boolean series. Missing values are not outliers.

## Why the pipeline is a list of specs

Suppose the working copy were the source of truth. Undo would need a snapshot of every previous frame. A bug in step 3 would be baked into step 4. Reset would depend on you still having the upload somewhere else.

A spec is small and boring: kind, columns, method, and string parameters. `replay` does this:

```python
current = original.copy(deep=True)
for spec in specs:
    current = apply_operation(current, spec).frame
```

Undo is `specs[:-1]`. Reset is `specs == []`. The timestamp on an earlier step does not change, because that step was not re-applied by the user. It was only replayed.

`commit_operation` is what the Apply button calls. It runs the step once more, at click time, and stores the row count, the cell count, and the UTC time. The preview you just looked at is not reused as the saved frame. If the controls changed, the preview token no longer matches and Apply is hidden.

## Missing values

`dropna(subset=columns)` drops a row when any selected column is missing. That is stricter than "drop the row only when every selected column is missing". The summary on the page says so. Use it when the row is useless without that field. Do not use it when a blank age is a real answer.

Fills use `Series.fillna`.

* Mean: `present.mean()`. Fine when the column is roughly symmetric. A single income of 25,000,000 moves it. An integer column becomes float, because the mean often is not a whole number. The note on the page says that.
* Median: `present.median()`. The middle value. The 25,000,000 does not set the fill. Prefer this for skewed numbers.
* Mode: `present.mode()`. Pandas sorts the tied values and returns them all. We take `iloc[0]`, so a tie becomes the alphabetically first label, or the smallest number. That is a choice, and it is written down.
* Custom: the string you typed. If the column is numeric, it has to parse with `float`. `Unknown` in an age column is an error, not a quiet conversion of the whole column to text.

If the column is entirely missing, the mean, median, and mode are undefined. The step raises `CleaningError` instead of filling with `NaN` and pretending it worked.

## Duplicates

```python
extra = frame.duplicated(subset=subset, keep="first")
result = frame.loc[~extra].copy()
```

`keep="first"` marks the later copies. That is the same count phase 3 calls "extra copies". The preview is those rows. The earliest row for each key stays. An empty column list is an error. It is not a synonym for "the whole row". The whole row is a separate choice, `subset=None`.

## Text

Missing cells stay missing. The string dtype's `str.strip`, `str.lower`, `str.upper`, and `str.title` preserve `<NA>`. Calling `astype(str)` on a missing value would have turned it into the word `"nan"`. That is a real bug, and the string dtype is how we avoid it.

Strip is only the ends of the string. It does not change `COLOMBO` into `Colombo`. That is a mapping, which you edit in a table of current value and replacement. Only pairs you actually change are stored. The match is on `str(value)`, so `" colombo "` and `"Colombo"` are different keys until you say otherwise.

Title case is `str.title()`. It will mangle some names. The caption says to read the preview.

## Types, and `errors="coerce"`

`pd.to_numeric(series, errors="coerce")` turns `"five"` into `NaN` and does not raise. That is convenient and dangerous if you stop there. CleanSheet then asks which original values were present and are now missing, and puts them in the preview. Apply is a second click labelled so you know those cells become missing.

Integers are not `astype(int)`, which cannot hold a missing value and would throw. They are pandas' nullable `Int64`. A value is kept only when it is finite and a whole number. `1.5` is listed as a failure. It is not rounded to `2` or cut to `1`.

Datetimes use `to_datetime(..., errors="coerce")`. The same rule: a value that does not parse is shown, and it becomes missing only if you apply. `03/04/2024` can still be read as the wrong month. The note tells you to check the order. The converter does not guess a currency suffix, so `12.50 USD` fails on purpose.

Text conversion is `astype("string")`. Ordinary values do not fail, and missing stays missing.

## Outliers

Removal calls `full_outlier_mask` with k = 1.5 or a z-score of 3. Those are the phase 3 defaults, not the slider on the report. A row is removed when any selected column flags it. If every selected column is too small, constant, or not numeric, the step errors and removes nothing. "Too small" is still five non-missing values.

Capping is different. The row stays.

```python
lower = float(present.quantile(lower_percentile / 100))
upper = float(present.quantile(upper_percentile / 100))
series.clip(lower=lower, upper=upper)
```

`quantile` ignores missing values. `clip` pulls numbers outside that window onto the bound and leaves missing cells missing. This is Winsorisation. It reduces the pull of an extreme point on a later mean, and it also hides how extreme the point was. Read the before/after sample before you apply it. The defaults are the 5th and 95th percentiles. You can move them. The lower bound has to be below the upper bound.

Keeping outliers is not a step. It adds nothing to the log.

## Export and formula injection

The cleaned CSV is the replayed frame, not a second copy someone edited by hand. The quality report is `build_quality_report` on the original and on that replay, plus the step list. The audit log is the applied records: name, columns, method, parameters, rows, cells, timestamp, summary.

A spreadsheet treats a cell that starts with `=`, `+`, `-`, or `@` as a formula. A text cell `=1+1` would run. `neutralize_formula` prefixes those cells with an apostrophe, and the same prefix is applied to every field of the audit CSV, because a column name from the file can itself be `=cmd`. Numeric columns are not prefixed. `-12.5` in a float column is a number. `-12.5` stored as text is prefixed, because the spreadsheet would still see the minus. JSON is not prefixed. JSON is not a grid of formulas.

Downloads are encoded as UTF-8 with a BOM so Excel reads non-English text as text.

## Tests worth copying

The pattern from phases 1 to 3 is still the one to use. Deep-copy the frame, call the function, assert the numbers, then `assert_frame_equal` against the copy.

Add the cases that used to throw:

* an empty frame
* a column that is entirely missing
* a frame with no missing values
* a frame with no numeric column
* three rows, which is too few for an outlier fence
* a bad method name, an empty column list, a custom fill that is not a number, percentiles in the wrong order

The export test builds a frame, applies one spec, writes the CSV, reads it back, and checks the filled value. A second assertion checks that `=1+1` came back as `'=1+1` and that `-12.5` in a float column did not grow an apostrophe.

## Suggested commits

1. `feat: add reviewed cleaning steps and a replayable pipeline`
2. `feat: replace the cleaning and export placeholders`
3. `test: cover cleaning, replay, undo, and formula-safe exports`
4. `docs: finish the README, learning notes, and screenshots`

Each of those should leave `pytest` green. The UI commit can land after the functions, because the tests do not need Streamlit.

## Interview questions

### 1. Why replay from the original instead of storing the working frame?

Because undo, reset, and the audit log then have one definition. The working table is a pure function of the upload and the list of specs. You cannot get a different result by clicking around, and you do not need a stack of full copies. The cost is that every redraw replays the list. For the sample files that is nothing. For a multi-million-row file it would be the thing to change, by caching the result of the current list and invalidating it when the list changes. The source of truth would still be the list.

### 2. Why is `errors="coerce"` not enough on its own?

`to_numeric(..., errors="coerce")` turns `"five"` into a missing value and continues. If you save that quietly, the user cannot tell a blank from a word you destroyed. CleanSheet runs the same conversion, then lists every original non-missing value that did not survive, and requires a second click to keep the result. Coercion is the mechanism. The preview is the control.

### 3. When do you fill with the mean, the median, or the mode?

Mean when the numeric column is roughly symmetric and outliers are not the story. Median when it is skewed or a few points are huge, because the mean follows those points and the median does not. Mode for categories, where "average" is meaningless, and for codes whose most common value is a fair guess. A custom sentinel when missing has a domain meaning, such as `Unknown`. None of these are innocent. Dropping the row deletes information. Filling invents it. The page says which invention you picked.

### 4. What does `drop_duplicates(keep="first")` actually remove?

Two identical rows produce one `True` from `duplicated(keep="first")`: the later one. `keep=False` would mark both, which is the right count for "these rows participate in a duplicate" and the wrong set to delete, because you would delete the only remaining copy. CleanSheet deletes the later copies and says so in the preview. A subset is the same function with `subset=`.

### 5. Why nullable `Int64`, and why is `1.5` not turned into `1`?

`astype(int)` cannot represent "this used to be the word five". Nullable `Int64` can hold `pd.NA`. A fractional number is not an integer, so it is reported as a failure and becomes missing only if you apply. Truncating it would look like a successful conversion and would be a silent change. The same standard is why `12.50 USD` is not parsed as `12.5` inside the converter. Stripping the currency is a different decision, and it belongs in a step you can see.

### 6. What is the difference between removing an outlier and capping it?

Removal drops the row, using the IQR fence or a z-score. You lose every other column on that row too. Capping keeps the row and replaces the extreme number with the percentile bound (`clip` after `quantile`). The mean of the column moves less, and you can no longer see how far the original point was. Both are destructive in different ways. Neither runs unless you preview and apply. "Keep" adds no step at all.

### 7. How do you stop a CSV download becoming a spreadsheet formula?

Excel and similar tools treat a cell that starts with `=`, `+`, `-`, or `@` as a formula. Prefix a text cell with an apostrophe and it is stored as text. Do that for the cleaned CSV and for the audit CSV, including a column name that is itself `=cmd`. Do not prefix a real numeric dtype, or every negative amount grows a quote and stops being a number. Document the split. JSON does not need the prefix.

### 8. How do you test that cleaning cannot mutate the upload?

Build a small frame whose right answer you can compute by hand. Deep-copy it. Call `fill_missing`, `drop_duplicate_rows`, `convert_columns`, `remove_outlier_rows`, and `replay`. Assert the new frame, then `assert_frame_equal` against the copy. Include an empty frame, an all-missing column, no missing values, no numeric column, and a three-row numeric column. Those are the calls that divide by zero, invent a mode, or pretend a quartile is stable. Keep Streamlit out of the module so this test never opens a browser.
