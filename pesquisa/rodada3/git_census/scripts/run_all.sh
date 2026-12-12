#!/usr/bin/env bash
# Reproduz integralmente o censo estrutural da rodada 3.
#
# Nao escreve nada no Notion, nao chama modelos de IA e nao baixa objetos
# Git LFS. A rede e usada para npm e os dois `git clone`.
#
# Uso:  ./run_all.sh <diretorio-de-trabalho> <diretorio-de-saida>
set -euo pipefail

WORK="${1:?uso: run_all.sh <workdir> <outdir>}"
OUT="${2:?uso: run_all.sh <workdir> <outdir>}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

PROVAS_COMMIT=8b6d93ee0a7eade250762cff18f0a664c76e1f5d
REV_MAR=d7f8e7a65f9bbdd4f181fe9feedf6780658257b9   # 28/03/2026
REV_MAI=7790f999202d91072f3858fb1725ea2a031e462a   # 14/05/2026

export GIT_LFS_SKIP_SMUDGE=1
mkdir "$WORK" "$OUT"

# --- 1. Clone da origem SEM materializar objetos LFS ------------------------
if [ ! -d "$WORK/provas-src" ]; then
    GIT_LFS_SKIP_SMUDGE=1 git clone https://github.com/CAECOMP/provas "$WORK/provas-src"
fi
git -C "$WORK/provas-src" checkout "$PROVAS_COMMIT"

if [ ! -d "$WORK/repo2notion" ]; then
    git clone https://github.com/vmenezesdev/repo2notion "$WORK/repo2notion"
fi

# --- 2. Censo estrutural (somente objetos Git + ponteiros) ------------------
python3 "$HERE/census.py" \
    --repo "$WORK/provas-src" --commit "$PROVAS_COMMIT" --out "$OUT"

# --- 3. Export limpo da arvore, com o filtro LFS DESLIGADO ------------------
# Sem isto o `git archive` aciona o smudge e comeca a baixar ~1,8 GB de LFS.
# Os arquivos exportados permanecem como ponteiros de ~131 bytes; o pipeline
# so usa nome/caminho/extensao, entao o resultado e identico.
mkdir "$WORK/tree"
GIT_LFS_SKIP_SMUDGE=1 git -C "$WORK/provas-src" \
    -c filter.lfs.smudge= -c filter.lfs.process= -c filter.lfs.required=false \
    archive "$PROVAS_COMMIT" | tar -x -C "$WORK/tree"

# --- 4. Toolchain isolada (nao toca o checkout do repo2notion) --------------
# tsx e a devDependency declarada pelo proprio repo2notion.
if [ ! -d "$WORK/toolchain/node_modules/tsx" ]; then
    mkdir -p "$WORK/toolchain"
    (cd "$WORK/toolchain" && npm init -y >/dev/null && npm i tsx@4.21.0 --no-audit --no-fund)
fi
LOADER="$WORK/toolchain/node_modules/tsx/dist/loader.mjs"

# --- 5. Replay local do pipeline, revisao de marco e de maio ----------------
for rev in "$REV_MAR" "$REV_MAI"; do
    git -C "$WORK/repo2notion" checkout --quiet "$rev"
    short="${rev:0:7}"
    REPLAY_REV="$rev" node --import "$LOADER" "$HERE/pipeline_replay.mts" \
        "$WORK/repo2notion" "$WORK/tree" "$OUT/pipeline_replay_$short.json"
done

# --- 6. Juncao manifesto x candidatos (base da reconciliacao futura) --------
python3 "$HERE/candidate_join.py" \
    --manifest "$OUT/source_manifest.csv" \
    --candidates "$OUT/pipeline_replay_d7f8e7a_candidates.csv" \
    --out "$OUT/candidate_join.csv" \
    --summary-out "$OUT/candidate_join_summary.json"

# --- 7. Proveniencia + hashes ----------------------------------------------
python3 "$HERE/make_provenance.py" --repo "$WORK/provas-src" \
    --r2n "$WORK/repo2notion" --commit "$PROVAS_COMMIT" --out "$OUT"

echo "Concluido. Artefatos em: $OUT"
