-- Quality views: one boolean column per cross-table or business rule, so that Great Expectations can
-- measure each rule with a tolerance ("mostly") and report how many rows break it.
-- Every view keeps the snapshot column: the same rules run on any version of the database.
-- The views live in quality_rules; load.py materialises them as tables in schema quality
-- (Great Expectations reads each table many times: computing the rules once is much faster).

CREATE SCHEMA IF NOT EXISTS quality;
CREATE SCHEMA IF NOT EXISTS quality_rules;

CREATE INDEX IF NOT EXISTS specialites_snapshot_cis ON raw.specialites (snapshot, cis);
CREATE INDEX IF NOT EXISTS presentations_snapshot_cis ON raw.presentations (snapshot, cis);
CREATE INDEX IF NOT EXISTS presentations_snapshot_cip13 ON raw.presentations (snapshot, cip13);
CREATE INDEX IF NOT EXISTS compositions_snapshot_cis ON raw.compositions (snapshot, cis);
CREATE INDEX IF NOT EXISTS liens_snapshot_code ON raw.liens_avis_ct (snapshot, code_dossier_has);

-- EAN-13 check digit: CIP13 codes are EAN-13 barcodes (prefix 34009 for French medicines).
CREATE OR REPLACE FUNCTION quality.ean13_is_valid(code TEXT) RETURNS BOOLEAN
LANGUAGE sql IMMUTABLE AS $$
    SELECT code ~ '^[0-9]{13}$'
       AND (10 - (SELECT SUM(substr(code, i, 1)::INT * CASE WHEN i % 2 = 0 THEN 3 ELSE 1 END)
                  FROM generate_series(1, 12) AS i) % 10) % 10 = substr(code, 13, 1)::INT
$$;

CREATE OR REPLACE VIEW quality_rules.specialites AS
SELECT s.snapshot, s.cis,
       EXISTS (SELECT 1 FROM raw.presentations p WHERE p.snapshot = s.snapshot AND p.cis = s.cis) AS has_presentation,
       EXISTS (SELECT 1 FROM raw.compositions c WHERE c.snapshot = s.snapshot AND c.cis = s.cis) AS has_composition,
       (s.numero_autorisation_europeenne IS NOT NULL) = (s.type_procedure_amm = 'Procédure centralisée')
           AS eu_number_matches_procedure,
       to_date(s.date_amm, 'DD/MM/YYYY') <= current_date AS date_amm_not_in_future
FROM raw.specialites s;

CREATE OR REPLACE VIEW quality_rules.presentations AS
SELECT p.snapshot, p.cis, p.cip13,
       EXISTS (SELECT 1 FROM raw.specialites s WHERE s.snapshot = p.snapshot AND s.cis = p.cis) AS medicine_exists,
       quality.ean13_is_valid(p.cip13) AS cip13_check_digit_valid,
       position(p.cip7 IN p.cip13) > 0 AS cip13_contains_cip7,
       (p.prix_medicament IS NULL) = (p.taux_remboursement IS NULL) AS price_if_and_only_if_reimbursed,
       c.prix_public IS NULL OR abs(c.prix_public - (c.prix_medicament + c.honoraires_dispensation)) <= 0.01
           AS public_price_adds_up,
       c.taux_remboursement IS NULL OR c.taux_remboursement IN ('15%', '30%', '65%', '100%')
           AS rate_is_an_official_rate,
       c.date_declaration_commercialisation <= current_date AS declaration_not_in_future,
       NOT (p.etat_commercialisation = 'Déclaration de commercialisation'
            AND EXISTS (SELECT 1 FROM raw.specialites s WHERE s.snapshot = p.snapshot AND s.cis = p.cis
                        AND s.etat_commercialisation = 'Non commercialisée')) AS marketing_status_consistent
FROM raw.presentations p
JOIN clean.presentations c ON c.snapshot = p.snapshot AND c.cip13 = p.cip13;

CREATE OR REPLACE VIEW quality_rules.compositions AS
SELECT c.snapshot, c.cis,
       EXISTS (SELECT 1 FROM raw.specialites s WHERE s.snapshot = c.snapshot AND s.cis = c.cis) AS medicine_exists,
       n.names = 1 AS one_name_per_substance_code
FROM raw.compositions c
JOIN (SELECT snapshot, code_substance, COUNT(DISTINCT denomination_substance) AS names
      FROM raw.compositions GROUP BY snapshot, code_substance) n
  ON n.snapshot = c.snapshot AND n.code_substance = c.code_substance;

CREATE OR REPLACE VIEW quality_rules.avis AS
SELECT 'SMR' AS avis_type, a.snapshot, a.cis, a.code_dossier_has,
       EXISTS (SELECT 1 FROM raw.specialites s WHERE s.snapshot = a.snapshot AND s.cis = a.cis) AS medicine_exists,
       EXISTS (SELECT 1 FROM raw.liens_avis_ct l WHERE l.snapshot = a.snapshot
               AND l.code_dossier_has = a.code_dossier_has) AS has_link_to_opinion,
       to_date(a.date_avis, 'YYYYMMDD') BETWEEN DATE '2002-01-01' AND current_date AS date_in_range
FROM raw.avis_smr a
UNION ALL
SELECT 'ASMR', a.snapshot, a.cis, a.code_dossier_has,
       EXISTS (SELECT 1 FROM raw.specialites s WHERE s.snapshot = a.snapshot AND s.cis = a.cis),
       EXISTS (SELECT 1 FROM raw.liens_avis_ct l WHERE l.snapshot = a.snapshot
               AND l.code_dossier_has = a.code_dossier_has),
       to_date(a.date_avis, 'YYYYMMDD') BETWEEN DATE '2002-01-01' AND current_date
FROM raw.avis_asmr a;

CREATE OR REPLACE VIEW quality_rules.groupes_generiques AS
SELECT g.snapshot, g.id_groupe,
       COUNT(*) FILTER (WHERE g.type_generique = '0') AS princeps_count,
       COUNT(*) AS members,
       COUNT(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM raw.specialites s
                                          WHERE s.snapshot = g.snapshot AND s.cis = g.cis)) AS members_not_in_base
FROM raw.groupes_generiques g
GROUP BY g.snapshot, g.id_groupe;

CREATE OR REPLACE VIEW quality_rules.disponibilite AS
SELECT d.snapshot, d.cis, d.code_statut,
       EXISTS (SELECT 1 FROM raw.specialites s WHERE s.snapshot = d.snapshot AND s.cis = d.cis) AS medicine_exists,
       d.cip13 IS NULL OR EXISTS (SELECT 1 FROM raw.presentations p WHERE p.snapshot = d.snapshot
                                  AND p.cip13 = d.cip13) AS presentation_exists,
       to_date(d.date_debut, 'DD/MM/YYYY') <= to_date(d.date_mise_a_jour, 'DD/MM/YYYY') AS start_not_after_update,
       (d.date_remise_disposition IS NOT NULL) = (d.code_statut = '4') AS back_in_stock_date_iff_status_4,
       to_date(d.date_debut, 'DD/MM/YYYY') <= current_date AS start_not_in_future
FROM raw.disponibilite d;

CREATE OR REPLACE VIEW quality_rules.mitm AS
SELECT m.snapshot, m.cis,
       EXISTS (SELECT 1 FROM raw.specialites s WHERE s.snapshot = m.snapshot AND s.cis = m.cis) AS medicine_exists,
       NOT EXISTS (SELECT 1 FROM raw.specialites s WHERE s.snapshot = m.snapshot AND s.cis = m.cis
                   AND trim(s.denomination) <> trim(m.denomination)) AS same_name_as_in_base,
       m.lien LIKE '%specid=' || m.cis AS link_points_to_itself
FROM raw.mitm m;
