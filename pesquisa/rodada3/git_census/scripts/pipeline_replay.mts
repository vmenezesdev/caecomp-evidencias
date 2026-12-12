/**
 * Replay LOCAL e SOMENTE-LEITURA do pipeline do repo2notion.
 *
 * Importa as funcoes REAIS do repo2notion (scan/extract/ai-refine/enrich) na
 * revisao indicada e reproduz `migrateRepo` ate a classificacao de candidatos.
 *
 * GARANTIAS:
 *   - NAO importa src/main.ts nem src/notion/*;
 *   - NAO chama exportToNotion, nao cria paginas, nao faz upload;
 *   - o unico caminho de rede possivel (callLLM) e substituido por um stub
 *     que apenas CONTA a chamada e lanca um sentinel; nenhum byte sai da maquina;
 *   - nao escreve resultados intermediarios no cwd (saveIntermediateResult
 *     nao e usado).
 *
 * Uso:
 *   node --experimental-transform-types pipeline_replay.ts <repo2notionSrc> <treeDir> <outFile>
 */

import { writeFileSync } from "node:fs";
import { resolve } from "node:path";

const [, , r2nSrc, treeDir, outFile] = process.argv;
if (!r2nSrc || !treeDir || !outFile) {
    throw new Error("uso: pipeline_replay.ts <repo2notionSrc> <treeDir> <outFile>");
}

// Neutraliza qualquer configuracao herdada do ambiente: queremos os DEFAULTS
// da revisao historica, nao o ambiente desta maquina.
for (const k of [
    "SCORE_THRESHOLD", "AI_SCORE_THRESHOLD", "REFINE_BATCH_SIZE",
    "AI_MAX_FILE_BYTES", "AI_MAX_FILE_METADATA_CHARS", "AI_ENABLED",
    "GEMINI_API_KEY", "GOOGLE_API_KEY", "NOTION_API_KEY", "NOTION_ROOT_PAGE_ID",
]) delete process.env[k];

const { scanRepository } = await import(resolve(r2nSrc, "src/scan/index.ts"));
const extract = await import(resolve(r2nSrc, "src/extract/index.ts"));
const aiRefine = await import(resolve(r2nSrc, "src/ai-refine/index.ts"));

const { collectFiles, dedupeUnicodeEquivalentPaths, removeGitPaths, removeLfsPaths } = extract;
const { refineMetadata } = aiRefine;

// --- Constantes replicadas de src/main.ts (nao exportadas la) ---------------
const DEFAULT_SCORE_THRESHOLD = 80;
const scoreThreshold = DEFAULT_SCORE_THRESHOLD;

// --- Estagios do pipeline, medidos um a um ---------------------------------
const root = await scanRepository(treeDir);

const sCollected = collectFiles(root);
const sNoLfs = removeLfsPaths(sCollected);
const sNoGit = removeGitPaths(sNoLfs);
const files = dedupeUnicodeEquivalentPaths(sNoGit);

// Contagem bruta da arvore (antes de qualquer filtro de collectFiles),
// para saber quantos arquivos os filtros de IGNORED_* removeram.
function countAllFiles(node: any): number {
    if (node.kind === "file") return 1;
    return (node.children ?? []).reduce((a: number, c: any) => a + countAllFiles(c), 0);
}
const totalScanned = countAllFiles(root);

// Reproduz as constantes de filtro de src/extract/index.ts (nao exportadas)
// APENAS para atribuir a cada arquivo removido a regra que o removeu.
// A contagem total vem sempre de collectFiles real, nunca desta copia.
const IGNORED_FILE_NAMES = new Set(["\u002eds_store","thumbs.db","desktop.ini",".replit","readme","readme.md","readme.txt","license","license.md",".gitignore",".gitattributes","package.json","package-lock.json","pnpm-lock.yaml","yarn.lock","tsconfig.json","jsconfig.json"]);
const IGNORED_EXTENSIONS = new Set(["db","tmp","temp","bak","old","orig","swp","lock","exe","jar","o","obj","class","pdsbak","workspace"]);
const IGNORED_PATH_MARKERS = ["/node_modules/","/.vscode/","/.idea/","/dist/","/build/","/coverage/","/target/","/bin/","/obj/","/__pycache__/","/.venv/","/venv/","/incremental_db/","/output_files/","/db_info/"];
const nc = (v: string) => String(v ?? "").normalize("NFC").replace(/\\/g, "/").replace(/\/+/g, "/").toLowerCase();

function allFiles(node: any): any[] {
    if (node.kind === "file") return [node];
    return (node.children ?? []).flatMap(allFiles);
}
const ignoredBreakdown: Record<string, number> = {};
const keptPaths = new Set(sCollected.map((f: any) => f.path));
for (const f of allFiles(root)) {
    if (keptPaths.has(f.path)) continue;
    const name = nc(f.name);
    const ext = String(f.extension ?? "").trim().toLowerCase();
    const marker = IGNORED_PATH_MARKERS.find((m) => nc(f.path).includes(m));
    const rule = IGNORED_FILE_NAMES.has(name) ? `name:${name}`
        : IGNORED_EXTENSIONS.has(ext) ? `ext:${ext}`
        : marker ? `pathMarker:${marker}` : "desconhecido";
    ignoredBreakdown[rule] = (ignoredBreakdown[rule] ?? 0) + 1;
}

// --- Stub de IA: conta e aborta; nunca chama a rede ------------------------
const AI_SENTINEL = Symbol("ai-required");
const aiWouldBeCalled: string[] = [];
const llmCaller = async (_prompt: string, file: any) => {
    aiWouldBeCalled.push(file.path);
    throw AI_SENTINEL;
};

type Row = {
    path: string;
    score: number | null;
    source: string | null;
    aiRequired: boolean;
};

const rows: Row[] = [];
for (const file of files) {
    try {
        const c = await refineMetadata(file, { llmCaller });
        rows.push({
            path: file.path,
            score: c.scoreMetadata.score,
            source: c.scoreMetadata.source,
            aiRequired: false,
        });
    } catch (e) {
        if (e !== AI_SENTINEL) throw e;
        // Score deterministico de regra, antes de qualquer contribuicao da IA.
        rows.push({ path: file.path, score: null, source: null, aiRequired: true });
    }
}

// Para os casos AI-dependentes precisamos do score de REGRA para limitar o
// resultado final. computeRuleScore e exportado; reconstruimos a entrada da
// mesma forma que refineMetadata faz.
const enrich = await import(resolve(r2nSrc, "src/enrich/index.ts"));
const { inferMetadata } = enrich;
const { computeRuleScore } = aiRefine;

const byPath = new Map(files.map((f: any) => [f.path, f]));
for (const r of rows) {
    if (!r.aiRequired) continue;
    const f: any = byPath.get(r.path);
    const raw = inferMetadata(f) || { title: f.name, sourcePath: f.path, tipo: "", disciplina: "", semester: "", tags: [] };
    r.score = computeRuleScore({
        title: raw.title,
        disciplina: raw.disciplina ?? "",
        tipo: raw.tipo ?? "",
        semester: raw.semester ?? "",
    }).score;
}

// --- Classificacao ---------------------------------------------------------
// computeFinalScore soma no maximo +15 (disciplina) +10 (tipo) +10 (semestre)
// = +35 sobre o score de regra. Logo um arquivo AI-dependente so pode
// alcancar o limiar 80 se seu score de regra ja for >= 45. Isso limita o
// numero de goodCandidates por cima e por baixo sem inventar respostas da IA.
const MAX_AI_BONUS = 35;

const deterministic = rows.filter((r) => !r.aiRequired);
const aiDependent = rows.filter((r) => r.aiRequired);

const detGood = deterministic.filter((r) => (r.score ?? 0) >= scoreThreshold);
const detBad = deterministic.filter((r) => (r.score ?? 0) < scoreThreshold);
const aiCanReach = aiDependent.filter((r) => (r.score ?? 0) + MAX_AI_BONUS >= scoreThreshold);
const aiCannotReach = aiDependent.filter((r) => (r.score ?? 0) + MAX_AI_BONUS < scoreThreshold);

const histogram: Record<string, number> = {};
for (const r of rows) {
    const sc = r.score ?? 0;
    const lo = Math.min(90, Math.floor(sc / 10) * 10);
    const b = `${lo}-${lo + 9}`;
    histogram[b] = (histogram[b] ?? 0) + 1;
}

const result = {
    repo2notion_revision: process.env.REPLAY_REV ?? "(informar)",
    tree_dir_note: "export limpo do commit (sem .git), ver README",
    score_threshold_active: scoreThreshold,
    max_ai_bonus_from_computeFinalScore: MAX_AI_BONUS,
    stages: {
        files_scanned_in_tree: totalScanned,
        after_collectFiles: sCollected.length,
        after_removeLfsPaths: sNoLfs.length,
        after_removeGitPaths: sNoGit.length,
        after_dedupeUnicodeEquivalentPaths: files.length,
        removed_by_collectFiles_ignore_rules: totalScanned - sCollected.length,
        removed_by_removeLfsPaths: sCollected.length - sNoLfs.length,
        removed_by_removeGitPaths: sNoLfs.length - sNoGit.length,
        removed_by_dedupeUnicode: sNoGit.length - files.length,
    },
    recordCandidates: rows.length,
    deterministic: {
        total: deterministic.length,
        good_score_ge_threshold: detGood.length,
        bad_score_lt_threshold: detBad.length,
    },
    ai_dependent: {
        total: aiDependent.length,
        ai_calls_that_would_be_made: aiWouldBeCalled.length,
        could_reach_threshold_with_max_ai_bonus: aiCanReach.length,
        cannot_reach_threshold_even_with_max_ai_bonus: aiCannotReach.length,
    },
    goodCandidates_bounds: {
        lower: detGood.length,
        upper: detGood.length + aiCanReach.length,
        note: "limite inferior = candidatos bons sem IA; limite superior assume que TODA chamada de IA retornaria o bonus maximo",
    },
    badCandidates_bounds: {
        lower: rows.length - (detGood.length + aiCanReach.length),
        upper: rows.length - detGood.length,
    },
    uncategorizedCandidates_note:
        "em d7f8e7a, uncategorizedCandidates === badCandidates (mesmo array, main.ts L83)",
    removed_by_collectFiles_breakdown: Object.fromEntries(
        Object.entries(ignoredBreakdown).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))),
    rule_score_histogram: Object.fromEntries(Object.entries(histogram).sort()),
};

writeFileSync(outFile, JSON.stringify(result, null, 2) + "\n");

// CSV por candidato, para cruzar com source_manifest.csv na proxima etapa.
const rel = (p: string) => p.slice(treeDir.length).replace(/^\/+/, "");
const csv = ["path,rule_score,ai_required,classification"];
for (const r of [...rows].sort((a, b) => a.path.localeCompare(b.path))) {
    const cls = !r.aiRequired
        ? ((r.score ?? 0) >= scoreThreshold ? "deterministic_good" : "deterministic_bad")
        : ((r.score ?? 0) + MAX_AI_BONUS >= scoreThreshold ? "ai_undetermined" : "ai_bad_regardless");
    csv.push(`"${rel(r.path).replace(/"/g, '""')}",${r.score},${r.aiRequired ? 1 : 0},${cls}`);
}
writeFileSync(outFile.replace(/\.json$/, "_candidates.csv"), csv.join("\n") + "\n");
console.log(JSON.stringify(result.stages, null, 2));
console.log("recordCandidates:", rows.length,
    "| det good:", detGood.length,
    "| ai-dependent:", aiDependent.length,
    "| good bounds:", detGood.length, "-", detGood.length + aiCanReach.length);
