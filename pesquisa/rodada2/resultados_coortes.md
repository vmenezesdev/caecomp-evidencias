# Cruzamentos por coorte — 2026-09-09

As consultas em `consultas_coortes.sql` foram reexecutadas diretamente sobre o data source `Materiais de Estudo` em 9 de setembro de 2026.

A coorte `L` é definida pela presença simultânea de `IdempotencyKey` e `OriginalPath`; `O` é seu complemento no estado consultado.

| Indicador | L (n=2.829) | O (n=126) | U (n=2.955) |
|---|---:|---:|---:|
| Arquivos e mídia | 2.257 (79,78%) | 59 (46,83%) | 2.316 (78,38%) |
| Disciplina | 2.791 (98,66%) | 125 (99,21%) | 2.916 (98,68%) |
| Professor | 76 (2,69%) | 38 (30,16%) | 114 (3,86%) |
| Etapa de Curadoria | 5 (0,18%) | 61 (48,41%) | 66 (2,23%) |
| Formulário | 0 (0,00%) | 9 (7,14%) | 9 (0,30%) |

## Curadoria

- `Pronto - nenhuma pendência`: 52
- `Aceito - pendente de formatação`: 13
- `Formatado - pendente de revisão`: 1
- vazio: 2.889

## Relações distintas

- valores distintos observados em `Disciplinas do Curso`: 52
- valores distintos observados em `Professores do Curso`: 4

## Temporalidade

- `L`: 2.829 registros criados em 29/03/2026, aproximadamente entre 16:55 e 20:02 UTC (cerca de 3 h 07 min);
- `O`: registros criados entre 21/10/2025 e 07/09/2026.

Esses resultados descrevem o estado consultado. Diferenças entre `L` e `O` não são tratadas como efeitos causais de um fluxo específico sem evidência por registro.
