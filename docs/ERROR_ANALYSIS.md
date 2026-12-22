# Error analysis

Source: `results/error_analysis/failures_baseline-dev_annotated.csv`. 258 of 258 failures annotated. Annotator: Claude (evidence rules from OCR text, samples checked against page images).
A failure can carry more than one category, so counts can sum to more than 258.

| Category | Failures | Share of annotated |
|---|---|---|
| wrong column: prior vs current year, or beginning vs end of year | 61 | 23.6% |
| OCR digit error copied by model | 47 | 18.2% |
| wrong column or row: Schedule H table | 26 | 10.1% |
| amount missing from OCR text | 23 | 8.9% |
| printed zero returned as null | 15 | 5.8% |
| count box garbled in OCR | 13 | 5.0% |
| state: used legal domicile line | 10 | 3.9% |
| name: name cut short | 10 | 3.9% |
| yes/no answer lost in OCR, model guessed | 9 | 3.5% |
| image digit misread | 7 | 2.7% |
| value in OCR text but model returned null | 6 | 2.3% |
| yes/no answered where form is blank | 6 | 2.3% |
| name: doing-business-as name used | 5 | 1.9% |
| zero written where XML is blank | 5 | 1.9% |
| sign error | 5 | 1.9% |
| wrong line on Form 990 Part I | 5 | 1.9% |
| name: spacing or punctuation differs from label | 2 | 0.8% |
| label: foreign-address filer has no state | 1 | 0.4% |
| yes/no misread | 1 | 0.4% |
| model wrong though value in OCR text | 1 | 0.4% |
| name: other entity or person | 1 | 0.4% |

## How the failures were annotated

The plan had Rohan annotating by hand. On 2026-12-22 he chose to have Claude do it instead. Every row was categorized from evidence computed on the OCR text of the page that holds the field: whether the expected value, the predicted value, or a number one or two digits away appears, and on which line. Each category was then checked by reading samples, and the cases the OCR text could not settle were checked against the page images (for example the yes/no columns on Schedule H Part III and line 6a). The notes column says what was seen for each row.

## What the categories add up to

| Theme | Categories | Failures | Share |
|---|---|---|---|
| Model reads the right page but takes the wrong cell | wrong column (Part I), wrong column or row (Schedule H), wrong line | 92 | 35.7% |
| OCR loses or changes the value | OCR digit error, amount missing from OCR, count box garbled, yes/no lost in OCR | 92 | 35.7% |
| Field meaning is ambiguous to the model | state from legal domicile line, name cut short, doing-business-as name, other name | 26 | 10.1% |
| Zero versus blank conventions | printed zero returned as null, zero written where XML is blank | 20 | 7.8% |
| Vision route reading errors | image digit misread, sign error | 12 | 4.7% |
| Other | value present but null, yes/no answered where blank, label quirks | 16 | 6.2% |

## Fix chosen: the largest category

**Wrong column on Form 990 Part I (61 failures, 23.6%).** Part I prints two numbers per line: prior year then current year (lines 8 to 19), or beginning of year then end of year (lines 20 to 22). In 55 of the 61 cases both numbers are on the same OCR line and the model took the first one. The other 6 go the other way (a current-year value for a prior-year field).

Fix: instead of asking for one value per line, the schema asks for both columns of each Part I line in the order they are printed, and the code picks the column each field needs. The model then places numbers by position rather than choosing between them.
