ALTER TABLE tbl_import_fanf_pdf
    ADD COLUMN IF NOT EXISTS pdf_value VARCHAR(23) NULL AFTER pdf_line,
    DROP PRIMARY KEY,
    ADD COLUMN fanf_pdf_import_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT FIRST,
    ADD PRIMARY KEY (fanf_pdf_import_id),
    ADD KEY idx_fanf_pdf_import_file (filedate, filename);

ALTER TABLE tbl_uebertrag_fanf_pdf
    ADD COLUMN IF NOT EXISTS pdf_value VARCHAR(23) NULL AFTER pdf_line,
    ADD COLUMN IF NOT EXISTS source_sequence BIGINT UNSIGNED NULL AFTER pdf_value,
    DROP PRIMARY KEY,
    ADD COLUMN fanf_pdf_archive_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT FIRST,
    ADD PRIMARY KEY (fanf_pdf_archive_id),
    ADD KEY idx_fanf_pdf_archive_file (filedate, filename);

-- The old raw archive stored labels only. Preserve those source rows, and add
-- canonical replay rows from the persisted parse so historic imports remain
-- replayable after the parsed table is removed. The insert is repeat-safe.
INSERT INTO tbl_uebertrag_fanf_pdf (
    filename
  , filedate
  , pdf_line
  , pdf_value
)
SELECT p.filename
     , p.filedate
     , p.funktion
     , CAST(p.beauftragung AS CHAR)
  FROM tbl_uebertrag_fanf_pdf_parsed p
 WHERE NOT EXISTS (
       SELECT 1
         FROM tbl_uebertrag_fanf_pdf a
        WHERE a.filename = p.filename
          AND a.filedate = p.filedate
          AND a.pdf_line = p.funktion
          AND a.pdf_value = CAST(p.beauftragung AS CHAR)
          AND a.source_sequence IS NULL
   );

INSERT INTO tbl_uebertrag_fanf_pdf (
    filename
  , filedate
  , pdf_line
  , pdf_value
)
SELECT p.filename
     , p.filedate
     , metadata.pdf_line
     , metadata.pdf_value
  FROM (
      SELECT filename
           , filedate
           , 'Forcast-Start' AS pdf_line
           , DATE_FORMAT(
                 DATE_SUB(MAX(start_date), INTERVAL IF(MAX(schicht) = 'Nachtschicht', 1, 0) DAY),
                 '%Y-%m-%d'
             ) AS pdf_value
        FROM tbl_uebertrag_fanf_pdf_parsed
       GROUP BY filename, filedate
      UNION ALL
      SELECT filename
           , filedate
           , 'Forecast-Ende'
           , DATE_FORMAT(
                 DATE_SUB(MAX(end_date), INTERVAL IF(MAX(schicht) = 'Nachtschicht', 1, 0) DAY),
                 '%Y-%m-%d'
             )
        FROM tbl_uebertrag_fanf_pdf_parsed
       GROUP BY filename, filedate
      UNION ALL
      SELECT filename
           , filedate
           , 'Schicht'
           , MAX(schicht)
        FROM tbl_uebertrag_fanf_pdf_parsed
       GROUP BY filename, filedate
  ) metadata
  JOIN (
      SELECT DISTINCT filename, filedate
        FROM tbl_uebertrag_fanf_pdf_parsed
  ) p
    ON p.filename = metadata.filename
   AND p.filedate = metadata.filedate
 WHERE NOT EXISTS (
       SELECT 1
         FROM tbl_uebertrag_fanf_pdf a
        WHERE a.filename = p.filename
          AND a.filedate = p.filedate
          AND a.pdf_line = metadata.pdf_line
          AND a.pdf_value = metadata.pdf_value
          AND a.source_sequence IS NULL
   );

DROP TABLE IF EXISTS tbl_uebertrag_fanf_pdf_parsed;
