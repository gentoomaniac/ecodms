# Invoice samples and the templates made from them

Samples: 36 Fortum, 14 Göta Energi and 32 grid invoices (2022-05 to 2026-12).
All have a text layer, so `pdftotext -layout` and `-bbox` show what the server
sees. Boxes below are PDF points on page 1, from `pdftotext -bbox`, and are
the ones in `tools/templates/*.json`.

## Kinds and keywords

| Kind | Issuer | Files | Layouts |
|---|---|---|---|
| Fortum | Fortum Markets AB | `Invoice-*.pdf` | two, see below |
| Göta Energi | Göta Energi AB (until 2023-12) | UUID-named `*.pdf` | one, stable 2022-11 to 2023-12 |
| Grid (elnät) | Vattenfall Eldistribution (payee "Vattenfall Kundservice AB") | `grid/*.PDF` | one, stable 2022-05 to 2024-06; the right-hand values shift by up to 5 pt because they are right-aligned |

Keyword findings, checked against every sample:

- **Keywords are case-insensitive and ignore line breaks.** `Betalningsinformation` matched the capitals `BETALNINGSINFORMATION` of the newer Fortum layout, and `Specifikation finns på nästa sida` matched although the invoice breaks the line after `på`. A keyword that tells two layouts apart has to differ in more than case or line break.
- **`!REGEX:` works line by line**, plain keywords across lines. The two Fortum layouts are told apart by the line `Oss tillhanda senast: <date>`, which only the 2024-2025 layout has on one line (the new one writes `OSS TILLHANDA SENAST` without a colon). The 2024-2025 template therefore requires the plain keyword `tillhanda senast:` and the new template excludes it with `!REGEX:tillhanda senast:`.
- **The server also reads text inside images.** A Göta Energi invoice (December 2023) carries a scanned page about the merger with Fortum, which contains `Faktura från Fortum`. The Fortum template therefore matched it too. Hence `Faktura- och OCR-nummer` as a further Fortum keyword, which occurs only in Fortum invoices.
- Page 1 of a Fortum invoice from January 2024 mentions `Göta Energi` (merger notice), so `Göta Energi` alone is not a Göta keyword; `Göta Energi AB` is.

| Template | Keywords |
|---|---|
| Gota | `Göta Energi AB`, `Fakturaperiod` |
| Fortum (2025-06 and later) | `Faktura från Fortum`, `Faktura- och OCR-nummer`, `!REGEX:tillhanda senast:` |
| Fortum 2024-2025 (2024-01 to 2025-05) | `Faktura från Fortum`, `Faktura- och OCR-nummer`, `tillhanda senast:` |
| Vattenfall Elnät | `Vattenfall Kundservice AB`, `Faktura elnät` |

## Data on page 1 at a stable position

| Data | Göta Energi | Fortum (new) | Fortum 2024-2025 | Vattenfall |
|---|---|---|---|---|
| Invoice date | 2022-03-05 | `8 december 2025` | `11 januari 2025` | 2022-03-04 |
| Invoice number | 9 digits | = OCR number | = OCR number, in groups `1234567 000 100 018` | 12 digits |
| Customer number | 123456 | 1234567 | 1234567 | 2000000001 |
| OCR number | 18 digits | 16 digits | `1234567 000 100 018` | 14 digits |
| Period | `20220201 - 20220228` after the prefix `Fakturaperiod:` | `1 nov 2025 - 30 nov 2025` | `1 dec 2024 - 31 dec 2024` | `2022-02-01 - 2022-02-28` |
| Due date | ISO, in the bottom table | ISO | `5 februari 2025` | ISO |
| Amount to pay | `1 234,00` (bottom table) | `1 234,56 kr` | `1 234 kr` (whole kronor) | `2 345,67` |

Not used, because they are not on page 1 or not at a fixed place: VAT amount
(Göta Energi has it in the bottom table, Fortum on page 2), consumption in kWh
(Fortum page 2, Göta Energi on the back, Vattenfall on page 2).

The Fortum invoices changed layout with the invoice of June 2025: the due
date and period moved into a table in the middle of the page, the amount
became a large figure on the left, and the OCR number lost its spaces.
Invoice date, invoice number and customer number stayed where they were. The new layout has two variants of the amount block (invoices up to 2026-03: the label `ATT BETALA` sits 5.7 pt lower than from 2026-04 on), so the amount box starts below the lower label.

In the Fortum specs `Rechnungsnummer` and `OCR-Nummer` read the same box in the 2024-2025 layout (the number is called "Faktura- och OCR-nummer"); the new layout has a separate OCR line.

**Exclusivity check:** all 36 Fortum samples were scanned at once with the final templates. 36 documents gave 36 `klassifizierung` rows, one each: the 17 invoices up to 2025-05 got the grouped number (`1234567 000 100 018`, 2024-2025 template), the 19 from 2025-06 on the plain number and an ISO due date (new template).

## Custom attributes

All `String`, shared by the three kinds: `Rechnungsnummer`, `Rechnungsdatum`,
`Fälligkeitsdatum`, `Betrag`, `Zeitraum`, `OCR-Nummer`, `Lieferant` (a fixed
text per template) and the existing `Kundnummer`.

## Findings

- **Swedish month names:** the server runs with `de_DE` and parses `d MMMM yyyy` only for some month names, apparently those that equal an English or German one, ignoring case: `oktober`, `november` and `december` worked, `januari` and `maj` did not (the document then silently gets the scanning day as its date). The other months were not tried; `februari`, `mars` and `augusti` should fail like `januari`. The Fortum templates therefore leave the built-in Datum empty and keep the invoice date as text in `Rechnungsdatum`. Göta Energi and Vattenfall write ISO dates and set Datum.
- **Amount and period boxes can't cut text.** A box only selects an area; no regex was found (a guess at its slot in the form field had no effect). Boxes are cut between the label and the value where it can be done: the Göta Energi period box starts inside the word `Fakturaperiod:20220201` and still reads `20220201 - 20220228`. The Fortum amount keeps its unit, `1 234,56 kr`, because the width of the figure varies and the unit follows right after it.
- **Numeric attributes:** see `custom-attributes.md`.
