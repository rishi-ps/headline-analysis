-- Build clean analysis tables from the raw Upworthy exploratory packages file.
-- Run by analysis/data.py with DuckDB; {raw_csv} is filled in at run time.

-- One row per arm ("package") of a headline test.
CREATE OR REPLACE TABLE arms AS
SELECT
    clickability_test_id                          AS test_id,
    column00                                      AS arm_id,
    created_at,
    headline,
    coalesce(excerpt, '')                         AS excerpt,
    coalesce(lede, '')                            AS lede,
    coalesce(eyecatcher_id, '')                   AS eyecatcher_id,
    impressions,
    clicks,
    clicks::DOUBLE / impressions                  AS ctr,
    coalesce(winner, false)                       AS editor_winner
FROM read_csv_auto('{raw_csv}')
WHERE impressions > 0
  AND clicks BETWEEN 0 AND impressions
  AND headline IS NOT NULL;

-- One row per test: size, baseline CTR and which page elements were varied.
CREATE OR REPLACE TABLE tests AS
WITH t AS (
    SELECT
        test_id,
        min(created_at)                                  AS started_at,
        count(*)                                         AS n_arms,
        sum(impressions)                                 AS impressions,
        sum(clicks)                                      AS clicks,
        median(impressions)                              AS median_arm_impressions,
        count(DISTINCT headline)      > 1                AS varies_headline,
        count(DISTINCT eyecatcher_id) > 1                AS varies_image,
        count(DISTINCT excerpt)       > 1                AS varies_excerpt,
        count(DISTINCT lede)          > 1                AS varies_lede,
        bool_or(editor_winner)                           AS editor_declared_winner
    FROM arms
    GROUP BY test_id
)
SELECT
    *,
    clicks::DOUBLE / impressions AS pooled_ctr,
    CASE
        WHEN NOT (varies_headline OR varies_image OR varies_excerpt OR varies_lede)
            THEN 'aa_identical'           -- visible content identical: a natural A/A test
        WHEN varies_headline AND NOT (varies_image OR varies_excerpt OR varies_lede)
            THEN 'headline_only'
        WHEN varies_image AND NOT (varies_headline OR varies_excerpt OR varies_lede)
            THEN 'image_only'
        ELSE 'other'
    END AS test_type
FROM t
WHERE n_arms >= 2;

-- Keep only arms that belong to a valid test.
DELETE FROM arms WHERE test_id NOT IN (SELECT test_id FROM tests);

-- Rank arms within each test by observed CTR (window function); rank 1 = observed winner.
CREATE OR REPLACE TABLE arms AS
SELECT
    a.*,
    row_number() OVER (PARTITION BY test_id ORDER BY ctr DESC, impressions DESC, arm_id) AS ctr_rank,
    count(*)     OVER (PARTITION BY test_id)                                            AS n_arms
FROM arms a;
