-- Consultas estruturadas reexecutadas em 2026-09-09 sobre
-- materiais
-- (Materiais de Estudo).
--
-- O arquivo registra a lógica analítica usada no manuscrito. A execução
-- depende do mecanismo SQL do conector do Notion, no qual o data source é
-- exposto como uma tabela identificada por sua tabela lógica "materiais".

WITH base AS (
  SELECT *,
    CASE
      WHEN NULLIF(TRIM("IdempotencyKey"), '') IS NOT NULL
       AND NULLIF(TRIM("OriginalPath"), '') IS NOT NULL
      THEN 'L'
      ELSE 'O'
    END AS cohort
  FROM "materiais"
)
SELECT
  cohort,
  COUNT(*) AS total,
  SUM(CASE WHEN "Arquivos e mídia" IS NOT NULL THEN 1 ELSE 0 END) AS with_files,
  SUM(CASE WHEN "Disciplinas do Curso" IS NOT NULL THEN 1 ELSE 0 END) AS with_discipline,
  SUM(CASE WHEN "Professores do Curso" IS NOT NULL THEN 1 ELSE 0 END) AS with_professor,
  SUM(CASE WHEN NULLIF(TRIM("Etapa de Curadoria"), '') IS NOT NULL THEN 1 ELSE 0 END) AS with_curation,
  SUM(CASE WHEN "Formulário" IS NOT NULL THEN 1 ELSE 0 END) AS with_form,
  MIN("Data de Criação") AS first_created,
  MAX("Data de Criação") AS last_created
FROM base
GROUP BY cohort
UNION ALL
SELECT
  'ALL' AS cohort,
  COUNT(*) AS total,
  SUM(CASE WHEN "Arquivos e mídia" IS NOT NULL THEN 1 ELSE 0 END),
  SUM(CASE WHEN "Disciplinas do Curso" IS NOT NULL THEN 1 ELSE 0 END),
  SUM(CASE WHEN "Professores do Curso" IS NOT NULL THEN 1 ELSE 0 END),
  SUM(CASE WHEN NULLIF(TRIM("Etapa de Curadoria"), '') IS NOT NULL THEN 1 ELSE 0 END),
  SUM(CASE WHEN "Formulário" IS NOT NULL THEN 1 ELSE 0 END),
  MIN("Data de Criação"),
  MAX("Data de Criação")
FROM base;

-- Distribuição dos estados editoriais e diversidade das relações.
SELECT
  'curation' AS metric,
  COALESCE(NULLIF(TRIM("Etapa de Curadoria"), ''), '(vazio)') AS value,
  COUNT(*) AS n
FROM "materiais"
GROUP BY COALESCE(NULLIF(TRIM("Etapa de Curadoria"), ''), '(vazio)')
UNION ALL
SELECT
  'distinct_discipline_relations',
  '',
  COUNT(DISTINCT "Disciplinas do Curso")
FROM "materiais"
WHERE "Disciplinas do Curso" IS NOT NULL
UNION ALL
SELECT
  'distinct_professor_relations',
  '',
  COUNT(DISTINCT "Professores do Curso")
FROM "materiais"
WHERE "Professores do Curso" IS NOT NULL;
