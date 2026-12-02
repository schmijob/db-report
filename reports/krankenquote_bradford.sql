-- Letzte 365 abgeschlossene Tage relativ zum DB-Serverdatum.
-- Aktueller Personalstamm (eg, beginn, ende), keine historische EG-SCD.
WITH
parameter AS (
    SELECT CURDATE() - INTERVAL 365 DAY AS von, CURDATE() AS bis_exklusiv
),
personal AS (
    SELECT p.persnr, p.beginn, p.ende
    FROM vp_personal_u p CROSS JOIN parameter z
    WHERE p.eg <> 'ZAK' AND p.beginn < z.bis_exklusiv AND p.ende >= z.von
),
soll AS (
    SELECT p.persnr, d.datum,
           ROW_NUMBER() OVER (PARTITION BY p.persnr ORDER BY d.datum) AS tag_nr
    FROM personal p
    JOIN tbl_datum d ON d.datum BETWEEN p.beginn AND p.ende
    CROSS JOIN parameter z
    WHERE d.arbeitstag = 1 AND d.datum >= z.von AND d.datum < z.bis_exklusiv
),
tage AS (
    SELECT s.persnr, s.datum, s.tag_nr,
           MAX(CASE WHEN b.anwesenheit IN ('Lfz', 'KG') THEN 1 ELSE 0 END) AS krank,
           MAX(CASE WHEN b.persnr IS NOT NULL THEN 1 ELSE 0 END) AS gebucht
    FROM soll s LEFT JOIN vp_buchungen b ON b.persnr = s.persnr AND b.datum = s.datum
    GROUP BY s.persnr, s.datum, s.tag_nr
),
-- Revisionen je gemeldetem Zeitraum aufloesen; ein Storno betrifft nur
-- denselben Code und Zeitraum, nicht jede andere Meldung an diesen Tagen.
historie_revisionen AS (
    SELECT f.*,
           ROW_NUMBER() OVER (
               PARTITION BY f.persnr, f.feld, f.wert, f.gueltig_von, f.gueltig_bis
               ORDER BY f.aenderungsdatum DESC,
                        (f.beschreibung LIKE '(Gelöscht)%') DESC,
                        f.filedate DESC, f.beschreibung
           ) AS revision_nr
    FROM tbl_uebertrag_aenderungen_fehlzeiten f
    JOIN personal p ON p.persnr = f.persnr
    CROSS JOIN parameter z
    WHERE f.feld = 'Fehlzeit' AND f.gueltig_bis >= z.von AND f.gueltig_von < z.bis_exklusiv
      AND EXISTS (SELECT 1 FROM tbl_abwesenheitsgrund a
                  WHERE a.kuerzel = f.wert AND a.feld = f.feld)
),
historie AS (
    SELECT f.persnr, t.datum, f.gueltig_von, f.gueltig_bis,
           f.wert, f.beschreibung, f.aenderungsdatum,
           ROW_NUMBER() OVER (
               PARTITION BY f.persnr, t.datum
               ORDER BY f.aenderungsdatum DESC,
                        f.filedate DESC, f.gueltig_von DESC, f.gueltig_bis DESC,
                        f.wert, f.beschreibung
           ) AS rn
    FROM historie_revisionen f
    JOIN tage t ON t.persnr = f.persnr AND t.krank = 1
        AND t.datum BETWEEN f.gueltig_von AND f.gueltig_bis
    WHERE f.revision_nr = 1 AND f.beschreibung NOT LIKE '(Gelöscht)%'
),
-- Nur nach Korrekturen verbliebene, als Krankheit klassifizierte Tage.
gueltig AS (
    SELECT h.*
    FROM historie h
    WHERE h.rn = 1 AND h.beschreibung NOT LIKE '(Gelöscht)%'
      AND EXISTS (SELECT 1 FROM tbl_abwesenheitsgrund a
                  WHERE a.kuerzel = h.wert AND a.feld = 'Fehlzeit'
                    AND a.anwesenheit IN ('Lfz','KG'))
),
-- Nur Zeitraeume mit ueberlebenden Tagen. Originalgrenzen fuer Ueberlappung
-- behalten: ein neuerer Zeitraum verdraengt am Schnitt die Tage des alten.
intervalle AS (
    SELECT persnr, gueltig_von, gueltig_bis, gueltig_von AS von, gueltig_bis AS bis
    FROM gueltig GROUP BY persnr, gueltig_von, gueltig_bis
),
vorgrenzen AS (
    SELECT i.*, MAX(bis) OVER (PARTITION BY persnr ORDER BY von, bis, gueltig_von, gueltig_bis
        ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS vorher_bis
    FROM intervalle i
),
gruppen AS (
    SELECT v.*, SUM(CASE WHEN vorher_bis IS NULL OR von > vorher_bis THEN 1 ELSE 0 END)
        OVER (PARTITION BY persnr ORDER BY von, bis, gueltig_von, gueltig_bis) AS fall_nr
    FROM vorgrenzen v
),
zuordnung AS (
    SELECT g.persnr, h.datum, MIN(g.fall_nr) AS fall_nr
    FROM gueltig h JOIN gruppen g ON g.persnr = h.persnr
        AND g.gueltig_von = h.gueltig_von AND g.gueltig_bis = h.gueltig_bis
    GROUP BY g.persnr, h.datum
),
fehlend AS (
    SELECT t.persnr, t.datum,
        t.tag_nr - ROW_NUMBER() OVER (PARTITION BY t.persnr ORDER BY t.datum) AS ersatz_fall
    FROM tage t LEFT JOIN zuordnung z ON z.persnr = t.persnr AND z.datum = t.datum
    WHERE t.krank = 1 AND z.fall_nr IS NULL
),
kennzahlen AS (
    SELECT t.persnr, COUNT(*) AS solltage, SUM(t.krank) AS krankentage,
        COUNT(DISTINCT CASE WHEN t.krank = 1 THEN z.fall_nr END) AS faelle_historie,
        COUNT(DISTINCT f.ersatz_fall) AS faelle_ersatz,
        SUM(CASE WHEN f.datum IS NOT NULL THEN 1 ELSE 0 END) AS tage_ohne_historie,
        SUM(1 - t.gebucht) AS tage_ohne_buchung
    FROM tage t
    LEFT JOIN zuordnung z ON z.persnr = t.persnr AND z.datum = t.datum
    LEFT JOIN fehlend f ON f.persnr = t.persnr AND f.datum = t.datum
    GROUP BY t.persnr
),
ergebnis AS (
    SELECT k.*, k.faelle_historie + k.faelle_ersatz AS krankheitsfaelle,
           POW(k.faelle_historie + k.faelle_ersatz, 2) * k.krankentage AS bradfordfaktor
    FROM kennzahlen k
)
SELECT CASE WHEN CURDATE() BETWEEN p.beginn AND p.ende THEN ROW_NUMBER() OVER (PARTITION BY (CURDATE() BETWEEN p.beginn AND p.ende) ORDER BY e.krankheitsfaelle DESC, e.krankentage DESC, e.persnr) END AS rang_faelle,
       CASE WHEN CURDATE() BETWEEN p.beginn AND p.ende THEN ROW_NUMBER() OVER (PARTITION BY (CURDATE() BETWEEN p.beginn AND p.ende) ORDER BY e.bradfordfaktor DESC, e.krankheitsfaelle DESC, e.persnr) END AS rang_bradford,
       CASE WHEN CURDATE() BETWEEN p.beginn AND p.ende THEN ROW_NUMBER() OVER (PARTITION BY (CURDATE() BETWEEN p.beginn AND p.ende) ORDER BY e.krankentage DESC, e.krankheitsfaelle DESC, e.persnr) END AS rang_tage,
       e.persnr, LEFT(SHA2(p.`name`, 256), 12) AS `name`,
       e.krankheitsfaelle, e.krankentage, e.solltage,
       e.krankentage / NULLIF(e.solltage,0) AS krankenquote,
       e.bradfordfaktor, e.faelle_historie, e.faelle_ersatz,
       e.tage_ohne_historie, e.tage_ohne_buchung,
       z.von AS zeitraum_von, z.bis_exklusiv - INTERVAL 1 DAY AS zeitraum_bis,
       CURDATE() AS stand
FROM ergebnis e
JOIN vp_personal_u p ON p.persnr = e.persnr
CROSS JOIN parameter z
ORDER BY rang_faelle IS NULL, rang_faelle, e.krankheitsfaelle DESC, e.krankentage DESC, e.persnr;
