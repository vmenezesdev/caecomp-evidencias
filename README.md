# Migração do acervo do CAECOMP · evidências 1.0.0

Este pacote acompanha o estudo sobre rastreabilidade e anexação na transição do Git para o Notion. A pergunta central é até onde os registros permitem localizar a origem de um material e verificar a presença de seu arquivo.

## Conferência rápida

Baixe o ZIP do commit citado no relatório, extraia os arquivos e execute na raiz com Python 3.9 ou superior.

```sh
python verificar.py
```

O programa usa a biblioteca padrão, confere SHA256SUMS com finais de linha LF e encerra com erro se detectar divergência. Para identificar a versão, confira o commit citado no PDF. Um manifesto distribuído junto com os arquivos permite detectar alterações acidentais. O vínculo com o estudo depende também da referência externa ao commit.

| Resultado | Evidência | Como conferir |
|---|---|---|
| Tabela 1, origem | [Resumo do censo](pesquisa/rodada3/git_census/resumo.json) | 3.366 caminhos menos 193 exclusões e 13 equivalências resultam em 3.160 candidatos. |
| Elegibilidade | [Cenário de março](pesquisa/rodada3/git_census/pipeline_replay_d7f8e7a.json) | Cada tripla de escore_ia_quantidade no resumo contém escore, dependência de IA (0 ou 1) e frequência. Com limiar 80, 2.904 atingem o corte pelas regras. Dos 44 dependentes de IA, até 16 podem atingir o corte com bônus máximo de 35. A versão executada em produção permanece incerta. |
| Tabela 2, destino | [Agregados publicados](pesquisa/rodada2/coortes.json) e [registro dos cruzamentos](pesquisa/rodada2/resultados_coortes.md) | As colunas seguem L, O, U. A primeira linha contém os denominadores. O script confere as somas e recalcula os 15 percentuais. Em L, 2.829 menos 2.257 resulta em 572 sem anexo na propriedade consultada. |
| Regra de seleção | [Consultas](pesquisa/rodada2/consultas_coortes.sql) | L exige chave e caminho preenchidos. O reúne o complemento e U representa o universo. A fonte original foi substituída por materiais. Acesso ao conector e mapeamento da tabela são necessários para novas consultas. |

## Alcance da evidência

A fonte histórica da Tabela 2 é o registro de resultados de 09/09/2026. coortes.json é uma transcrição estruturada desse registro. A concordância aritmética permite auditar a apresentação dos resultados. A extração original e a unicidade individual dependem de registros históricos indisponíveis neste pacote. Uma consulta atual constitui outra observação. O SQL mede presença por valor não nulo nos campos de arquivo e relação. A semântica de listas vazias depende do conector.

O pacote contém recortes dos JSON de março e maio e um resumo recalculado dos manifestos. Os nove hashes em [provenance.json](pesquisa/rodada3/git_census/provenance.json) correspondem às saídas integrais históricas. Os arquivos distribuídos aqui têm hashes próprios em SHA256SUMS. Quatro documentos de apoio (README.md, PR_BODY.md, article_ready.md e summary.md) divergiram do registro anterior e ficaram fora da validação histórica. Os nove arquivos de dados e cinco scripts originais coincidiram após normalização LF. O lançador público foi adaptado para exigir pastas novas e impedir a materialização LFS também no checkout.

## Reprodução a partir do Git

Use Linux com sistema de arquivos sensível a maiúsculas e que preserve Unicode, Git, Git LFS, Bash, tar, Python 3.9+, Node.js 20+ e npm. Reserve espaço para clonar o histórico. O lançador acessa os repositórios públicos [CAECOMP/provas](https://github.com/CAECOMP/provas) e [repo2notion](https://github.com/vmenezesdev/repo2notion) em revisões fixadas no script, além do npm para instalar tsx 4.21.0. Ele trabalha com ponteiros LFS, sem chamadas a modelos ou escrita no Notion. Execute a partir da raiz, com dois caminhos absolutos inéditos.

```sh
bash pesquisa/rodada3/git_census/scripts/run_all.sh "$PWD/trabalho" "$PWD/saida"
python3 verificar.py --origem "$PWD/saida"
```

A segunda etapa recalcula os indicadores a partir de source_manifest.csv e candidate_join.csv e compara os nove hashes. Uma divergência de bytes requer examinar versões, ordenação e serialização antes de interpretar efeitos nos resultados. A reprodução gera caminhos do acervo localmente. Mantenha essas saídas fora de novas publicações.

A junção relaciona arquivos da origem aos candidatos do migrador. A correspondência individual com o Notion e a integridade dos anexos continuam em aberto. Os quatro candidatos acima de 20 MiB foram identificados pelo tamanho lógico, declarado nos ponteiros quando aplicável. A causa dos 572 casos continua indeterminada.
