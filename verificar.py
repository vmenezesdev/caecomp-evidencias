"""Conferência offline ou recontagem de manifestos locais. Python 3.9+."""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path, PurePosixPath
from statistics import median

ROOT = Path(__file__).resolve().parent
GIT = ROOT / "pesquisa/rodada3/git_census"
NOTION = ROOT / "pesquisa/rodada2"


def check(actual, expected, label):
    if actual != expected:
        raise SystemExit(f"Divergência em {label}: {actual!r} vs {expected!r}")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def recount(folder):
    def rows(name):
        with (folder / name).open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream))

    files = rows("source_manifest.csv")
    candidates = rows("candidate_join.csv")
    parents = {d for f in files for d in PurePosixPath(f["path"]).parents}
    depths = [int(f["depth"]) for f in files]
    pointers = [f for f in files if f["is_lfs_pointer"] == "1"]
    scores = Counter((int(c["rule_score"]), int(c["ai_required"])) for c in candidates)
    groups = Counter(f["normalized_path"] for f in files)
    keys = {c["normalized_path"] for c in candidates}
    check(len(keys), len(candidates), "unicidade dos candidatos")
    check(len(keys.difference(groups)), 0, "junção com a origem")
    return {
        "caminhos": len(files),
        "diretorios": len(parents - {PurePosixPath(".")}),
        "extensoes": len({f["extension_normalized"] for f in files}),
        "mediana": median(depths), "maximo": max(depths),
        "semestres": sum(bool(re.match(r"^S(0[1-9]|10)", f["top_level_directory"])) for f in files),
        "ponteiros": len(pointers),
        "oids": len({f["lfs_oid_sha256"] for f in pointers}),
        "bytes_declarados": sum(int(f["lfs_declared_size"]) for f in pointers),
        "excluidos": sum(n for k, n in groups.items() if k not in keys),
        "equivalentes": sum(groups[k] - 1 for k in keys),
        "candidatos": len(candidates),
        "acima_20_MiB": sum(int(c["physical_size_bytes"]) > 20 * 1024**2 for c in candidates),
        "escore_ia_quantidade": [[s, a, n] for (s, a), n in sorted(scores.items())],
    }


def origin(data):
    hist = data["escore_ia_quantidade"]
    minimum = sum(n for score, ai, n in hist if not ai and score >= 80)
    possible = sum(n for score, ai, n in hist if ai and score + 35 >= 80)
    check(sum(n for _, ai, n in hist if ai), 44, "dependentes de IA")
    total = data["caminhos"] - data["excluidos"] - data["equivalentes"]
    check(total, sum(n for _, _, n in hist), "escores")
    check(total, data["candidatos"], "candidatos")
    replay = read(GIT / "pipeline_replay_d7f8e7a.json")
    check(total, replay["recordCandidates"], "reprodução de março")
    check(minimum, replay["goodCandidates_bounds"]["lower"], "mínimo")
    check(minimum + possible, replay["goodCandidates_bounds"]["upper"], "máximo")
    for key, expected in zip(("caminhos", "diretorios", "extensoes", "ponteiros", "oids",
                              "excluidos", "equivalentes", "candidatos", "acima_20_MiB"),
                             (3366, 654, 109, 1831, 1778, 193, 13, 3160, 4)):
        check(data[key], expected, key)
        print(key, data[key])
    print("Elegibilidade condicional", minimum, minimum + possible)
    print("Percentual em semestres", round(100 * data["semestres"] / data["caminhos"], 1))


def destination():
    counts = read(NOTION / "coortes.json")
    sizes = counts.pop("Indicador")
    check(sizes, [2829, 126, 2955], "denominadores")
    source = (NOTION / "resultados_coortes.md").read_text(encoding="utf-8")
    for label, values in counts.items():
        left, other, total = values
        check(left + other, total, label)
        row = next(line for line in source.splitlines() if line.startswith("| " + label + " |"))
        cells = []
        for n, size in zip(values, sizes):
            if not 0 <= n <= size:
                raise ValueError(label)
            cells.append(f"{n:,}".replace(",", ".") + f" ({100*n/size:.2f}%)".replace(".", ","))
        check([s.strip() for s in row.split("|")[2:-1]], cells, label)
        print(label, *cells)
    missing = sizes[0] - counts["Arquivos e mídia"][0]
    check(missing, 572, "sem anexo em L")
    print(f"Sem anexo em L: {missing} ({100*missing/sizes[0]:.2f}%)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--origem", type=Path, help="Diretório local de saídas do censo")
    args = parser.parse_args()
    for line in (ROOT / "SHA256SUMS").read_text().splitlines():
        checksum, name = line.split("  ", 1)
        check(digest(ROOT / name), checksum, name)
    data = read(GIT / "resumo.json")
    if args.origem:
        check(recount(args.origem), data, "recontagem dos manifestos")
        for name, checksum in read(GIT / "provenance.json").items():
            check(digest(args.origem / name), checksum, name)
        print("Nove saídas históricas conferidas.")
    origin(data)
    destination()
    print("OK. Conferência dos agregados, sem consulta ao Notion.")
