# Table definitions

Table definitions and table-specific documentation belong here. Keep business
meaning and approved usage in `docs/architecture/`.

## FANF PDF

`tbl_import_fanf_pdf` stores rows extracted with the `FANF PDF` db-workbench
profile. `filename` and `filedate` identify the source PDF; `pdf_line` is the
left text label and `pdf_value` is the separately extracted right-hand value.
Repeated labels are valid, so both staging and raw archive tables use generated
row IDs instead of unique keys on the text.

`tbl_uebertrag_fanf_pdf` is the sole persistent PDF archive. It stores each
extracted label and value, including repeated labels. `source_sequence` keeps
the Python parser's row order for new files. The procedure derives its
per-function rows in a temporary table from this archive; calling it with an
empty staging table replays the archived files. The former persistent
`tbl_uebertrag_fanf_pdf_parsed` table is removed. Since the old raw archive had
labels without values, the migration adds canonical replay rows from the old
parsed table before dropping it; this preserves historic function values and
forecast metadata without depending on the translation table.

Rows with values match their label directly to `tbl_stamm_funktionen.funktion`.
Identical rows are deduplicated for normalization, and unknown numeric labels,
conflicting values, and missing forecast metadata are rejected. The procedure
does not consult the legacy translation table.

One known PDF error is handled narrowly during normalization: the first
`Staplerfahrer` row after the `Warenausgang:` section marker becomes the
existing `LBH Teamleiter / Koordinator` function with value `0`. Other
`Staplerfahrer` rows remain unchanged.
