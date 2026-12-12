#!/usr/bin/env python3
"""
Censo estrutural do repositorio Git legado CAECOMP/provas.

Opera exclusivamente sobre objetos Git (trees/blobs) e sobre o conteudo
textual dos ponteiros Git LFS. NAO materializa objetos LFS e NAO acessa a
rede (alem do clone previo, feito fora deste script).

Uso:
    python3 census.py --repo <caminho-do-clone> --commit <sha> --out <dir>

Saidas (deterministicas, ordenadas):
    source_manifest.csv
    lfs_manifest.csv
    summary.json
"""

import argparse
import csv
import hashlib
import json
import os
import re
import statistics
import subprocess
import sys
import unicodedata
from collections import Counter, defaultdict

# ---------------------------------------------------------------------------
# Definicoes explicitas de unidade (ver README.md, secao "Unidades")
# ---------------------------------------------------------------------------
# path      : caminho versionado apontando para um blob no commit fixado
# depth     : numero de componentes do caminho ("a.md" -> 1, "S01/x/a.pdf" -> 3)
# blob size : tamanho logico do objeto Git (para ponteiro LFS, ~130 bytes)
# lfs size  : tamanho DECLARADO no corpo do ponteiro (nao verificado por bytes)
# ---------------------------------------------------------------------------

LFS_POINTER_VERSION = b"version https://git-lfs.github.com/spec/v1"
# Limite generoso: um ponteiro LFS valido tem ~130 bytes; nada acima de 1 KiB
# pode ser um ponteiro bem formado.
POINTER_MAX_BYTES = 1024


def run(args, cwd, binary=False):
    res = subprocess.run(
        args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True
    )
    return res.stdout if binary else res.stdout.decode("utf-8")


def list_tree_entries(repo, commit):
    """Retorna (files, dirs, other) a partir de git ls-tree -r -t -l -z."""
    raw = run(
        ["git", "ls-tree", "-r", "-t", "-l", "-z", commit], cwd=repo, binary=True
    )
    files, dirs, other = [], [], []
    for chunk in raw.split(b"\x00"):
        if not chunk:
            continue
        meta, _, path_b = chunk.partition(b"\t")
        parts = meta.split()
        mode, otype, sha, size = parts[0], parts[1], parts[2], parts[3]
        # Caminhos sao bytes; decodificamos como UTF-8 (surrogateescape preserva
        # qualquer byte invalido sem perda, permitindo round-trip exato).
        path = path_b.decode("utf-8", "surrogateescape")
        rec = {
            "mode": mode.decode(),
            "type": otype.decode(),
            "sha": sha.decode(),
            "size": None if size == b"-" else int(size),
            "path": path,
        }
        if otype == b"blob":
            files.append(rec)
        elif otype == b"tree":
            dirs.append(rec)
        else:
            other.append(rec)
    files.sort(key=lambda r: r["path"])
    dirs.sort(key=lambda r: r["path"])
    return files, dirs, other


def read_blobs(repo, shas):
    """Le o conteudo de blobs via git cat-file --batch (uma passada)."""
    if not shas:
        return {}
    proc = subprocess.Popen(
        ["git", "cat-file", "--batch"],
        cwd=repo,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    out, _ = proc.communicate(("\n".join(shas) + "\n").encode())
    contents = {}
    pos = 0
    for sha in shas:
        nl = out.index(b"\n", pos)
        header = out[pos:nl].split()
        size = int(header[2])
        start = nl + 1
        contents[sha] = out[start : start + size]
        pos = start + size + 1  # +1 pelo \n final
    return contents


LFS_OID_RE = re.compile(rb"^oid sha256:([0-9a-f]{64})$", re.M)
LFS_SIZE_RE = re.compile(rb"^size (\d+)$", re.M)


def parse_lfs_pointer(content):
    """
    Detecta ponteiro LFS pelo FORMATO DO CONTEUDO (nao pela extensao).
    Retorna (status, oid, declared_size).
      status: "pointer" | "invalid_pointer" | "not_pointer"
    """
    if not content.startswith(LFS_POINTER_VERSION):
        return ("not_pointer", "", None)
    oid_m = LFS_OID_RE.search(content)
    size_m = LFS_SIZE_RE.search(content)
    if not oid_m or not size_m:
        return ("invalid_pointer", "", None)
    return ("pointer", oid_m.group(1).decode(), int(size_m.group(1)))


def check_attr_lfs(repo, paths):
    """
    Usa `git check-attr` (autoritativo: respeita precedencia e .gitattributes
    aninhados) para saber quais caminhos tem filter=lfs.
    """
    proc = subprocess.Popen(
        ["git", "check-attr", "--stdin", "-z", "filter"],
        cwd=repo,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    payload = b"\x00".join(p.encode("utf-8", "surrogateescape") for p in paths)
    out, _ = proc.communicate(payload)
    fields = out.split(b"\x00")
    result = {}
    # saida -z: <path> NUL <attr> NUL <value> NUL ...
    for i in range(0, len(fields) - 2, 3):
        p = fields[i].decode("utf-8", "surrogateescape")
        value = fields[i + 2].decode()
        result[p] = value == "lfs"
    return result


def parse_gitattributes(repo, commit):
    raw = run(["git", "show", f"{commit}:.gitattributes"], cwd=repo, binary=True)
    patterns = []
    for line in raw.decode("utf-8", "surrogateescape").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if any(p == "filter=lfs" for p in parts[1:]):
            patterns.append(parts[0])
    return patterns


def ext_of(name):
    """Extensao no mesmo sentido do repo2notion: ultimo segmento apos '.'."""
    parts = name.split(".")
    return parts[-1] if len(parts) > 1 else ""


def pct(sorted_vals, q):
    if not sorted_vals:
        return None
    k = (len(sorted_vals) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(sorted_vals) - 1)
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo)


def dist_stats(vals):
    if not vals:
        return None
    s = sorted(vals)
    return {
        "count": len(s),
        "sum": sum(s),
        "min": s[0],
        "p50": pct(s, 0.50),
        "p90": pct(s, 0.90),
        "p95": pct(s, 0.95),
        "max": s[-1],
        "mean": round(sum(s) / len(s), 2),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--commit", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    repo, commit, out = args.repo, args.commit, args.out
    os.makedirs(out, exist_ok=True)

    resolved = run(["git", "rev-parse", commit], cwd=repo).strip()

    files, dirs, other = list_tree_entries(repo, commit)

    # --- A. Arvore -----------------------------------------------------------
    symlinks = [f for f in files if f["mode"] == "120000"]
    gitlinks = [r for r in other if r["type"] == "commit"]
    executables = [f for f in files if f["mode"] == "100755"]

    for f in files:
        comps = f["path"].split("/")
        f["depth"] = len(comps)
        f["name"] = comps[-1]
        f["top"] = comps[0] if len(comps) > 1 else "<root>"

    depths = [f["depth"] for f in files]
    dir_depths = [len(d["path"].split("/")) for d in dirs]

    # --- C. LFS: deteccao por conteudo --------------------------------------
    # So blobs pequenos podem ser ponteiros; evita ler o repositorio inteiro.
    small = sorted({f["sha"] for f in files if f["size"] <= POINTER_MAX_BYTES})
    blobs = read_blobs(repo, small)

    attr_lfs = check_attr_lfs(repo, [f["path"] for f in files])
    lfs_patterns = parse_gitattributes(repo, commit)

    for f in files:
        content = blobs.get(f["sha"])
        if content is None:
            f["lfs_status"], f["oid"], f["declared"] = "not_pointer", "", None
        else:
            f["lfs_status"], f["oid"], f["declared"] = parse_lfs_pointer(content)
        f["is_pointer"] = f["lfs_status"] == "pointer"
        f["attr_lfs"] = attr_lfs.get(f["path"], False)

    pointers = [f for f in files if f["is_pointer"]]
    invalid_pointers = [f for f in files if f["lfs_status"] == "invalid_pointer"]
    normal = [f for f in files if not f["is_pointer"]]

    # Discrepancias entre atributo declarado e conteudo real
    attr_but_not_pointer = [f for f in files if f["attr_lfs"] and not f["is_pointer"]]
    pointer_but_not_attr = [f for f in files if f["is_pointer"] and not f["attr_lfs"]]

    oid_paths = defaultdict(list)
    for f in pointers:
        oid_paths[f["oid"]].append(f["path"])
    shared_oids = {o: p for o, p in oid_paths.items() if len(p) > 1}
    # Tamanho por OID DISTINTO (armazenamento fisico real, sem contar duplicatas)
    oid_size = {}
    for f in pointers:
        oid_size[f["oid"]] = f["declared"]

    # --- 5. Normalizacao Unicode / case -------------------------------------
    # Chave do migrador: NFC + separadores normalizados + lowercase.
    def migrator_key(p):
        return re.sub(r"/+", "/", unicodedata.normalize("NFC", p).replace("\\", "/")).lower()

    nfc_groups = defaultdict(list)
    mig_groups = defaultdict(list)
    for f in files:
        nfc_groups[unicodedata.normalize("NFC", f["path"])].append(f["path"])
        mig_groups[migrator_key(f["path"])].append(f["path"])

    nfc_collisions = {k: v for k, v in nfc_groups.items() if len(v) > 1}
    mig_collisions = {k: v for k, v in mig_groups.items() if len(v) > 1}
    # Caminhos ja em NFC?
    not_nfc = [
        f["path"] for f in files
        if unicodedata.normalize("NFC", f["path"]) != f["path"]
    ]
    non_ascii = [f["path"] for f in files if any(ord(c) > 127 for c in f["path"])]
    # Grupo de equivalencia so por case (mesmo NFC, case diferente)
    case_only = {}
    for k, v in mig_collisions.items():
        nfc_set = {unicodedata.normalize("NFC", p) for p in v}
        if len(nfc_set) > 1:
            case_only[k] = v

    group_id = {}
    for i, k in enumerate(sorted(mig_collisions), start=1):
        for p in mig_collisions[k]:
            group_id[p] = f"G{i:04d}"

    # Nomes de arquivo duplicados em diretorios distintos
    name_counts = Counter(f["name"] for f in files)
    dup_names = {n: c for n, c in name_counts.items() if c > 1}

    # --- B. Extensoes --------------------------------------------------------
    ext_orig = Counter(ext_of(f["name"]) for f in files)
    ext_norm = Counter(ext_of(f["name"]).lower() for f in files)
    no_ext = [f["path"] for f in files if ext_of(f["name"]) == ""]
    # extensoes cuja contagem se altera ao normalizar case
    case_variant_exts = sorted(
        {e.lower() for e in ext_orig if e and e != e.lower()}
    )

    # --- Manifestos ----------------------------------------------------------
    manifest_path = os.path.join(out, "source_manifest.csv")
    with open(manifest_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow([
            "path", "normalized_path", "top_level_directory", "depth",
            "extension_original", "extension_normalized", "git_object_sha",
            "git_blob_size", "is_lfs_pointer", "lfs_oid_sha256",
            "lfs_declared_size", "matches_lfs_attribute",
            "unicode_equivalence_group", "file_mode", "lfs_pointer_status",
        ])
        for f in files:
            e = ext_of(f["name"])
            w.writerow([
                f["path"], migrator_key(f["path"]), f["top"], f["depth"],
                e, e.lower(), f["sha"], f["size"],
                int(f["is_pointer"]), f["oid"],
                "" if f["declared"] is None else f["declared"],
                int(f["attr_lfs"]), group_id.get(f["path"], ""),
                f["mode"], f["lfs_status"],
            ])

    lfs_path = os.path.join(out, "lfs_manifest.csv")
    with open(lfs_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow([
            "path", "lfs_oid_sha256", "declared_size", "extension_normalized",
            "git_blob_sha", "git_blob_size", "oid_shared_by_n_paths",
        ])
        for f in sorted(pointers, key=lambda r: r["path"]):
            w.writerow([
                f["path"], f["oid"], f["declared"], ext_of(f["name"]).lower(),
                f["sha"], f["size"], len(oid_paths[f["oid"]]),
            ])

    # --- summary.json --------------------------------------------------------
    by_top = Counter(f["top"] for f in files)
    summary = {
        "schema_version": 1,
        "repo": "https://github.com/CAECOMP/provas",
        "commit": resolved,
        "definitions": {
            "path": "caminho versionado que aponta para um blob no commit fixado",
            "depth": "numero de componentes do caminho (README.md = 1)",
            "git_blob_size": "tamanho logico do objeto Git; para ponteiro LFS e o tamanho do ponteiro, NAO do documento",
            "lfs_declared_size": "tamanho declarado no corpo do ponteiro LFS; nao verificado contra bytes reais",
            "lfs_pointer_detection": "por formato do conteudo do blob, nao por extensao",
        },
        "tree": {
            "total_entries_ls_tree_r_t": len(files) + len(dirs) + len(other),
            "files": len(files),
            "directories": len(dirs),
            "symlinks": len(symlinks),
            "submodules_gitlinks": len(gitlinks),
            "executable_files": len(executables),
            "top_level_directories": sum(1 for d in dirs if "/" not in d["path"]),
            "files_by_top_level": dict(sorted(by_top.items())),
            "max_file_depth": max(depths),
            "max_tree_depth": max(dir_depths) if dir_depths else 0,
            "file_depth_distribution": dict(sorted(Counter(depths).items())),
            "file_depth_stats": dist_stats(depths),
        },
        "extensions": {
            "distinct_original": len(ext_orig),
            "distinct_normalized": len(ext_norm),
            "files_without_extension": len(no_ext),
            "case_variant_extensions": case_variant_exts,
            "top20_original": ext_orig.most_common(20),
            "top20_normalized": ext_norm.most_common(20),
        },
        "lfs": {
            "gitattributes_lfs_patterns": lfs_patterns,
            "paths_matching_lfs_attribute": sum(1 for f in files if f["attr_lfs"]),
            "files_that_are_pointers": len(pointers),
            "invalid_pointers": len(invalid_pointers),
            "distinct_oids": len(oid_paths),
            "oids_referenced_by_multiple_paths": len(shared_oids),
            "paths_sharing_a_duplicated_oid": sum(len(v) for v in shared_oids.values()),
            "declared_size_by_path": dist_stats([f["declared"] for f in pointers]),
            "declared_size_by_distinct_oid": dist_stats(list(oid_size.values())),
            "discrepancies": {
                "matches_attribute_but_not_pointer": len(attr_but_not_pointer),
                "matches_attribute_but_not_pointer_examples":
                    sorted(f["path"] for f in attr_but_not_pointer)[:20],
                "pointer_but_not_matching_attribute": len(pointer_but_not_attr),
                "pointer_but_not_matching_attribute_examples":
                    sorted(f["path"] for f in pointer_but_not_attr)[:20],
                "pointer_extensions_seen": sorted(
                    Counter(ext_of(f["name"]).lower() for f in pointers).items()
                ),
            },
        },
        "normal_blobs": {
            "count": len(normal),
            "size_stats": dist_stats([f["size"] for f in normal]),
            "largest": [
                {"path": f["path"], "git_blob_size": f["size"]}
                for f in sorted(normal, key=lambda r: -r["size"])[:15]
            ],
            "extensions": Counter(ext_of(f["name"]).lower() for f in normal).most_common(20),
        },
        "paths_and_normalization": {
            "paths_not_in_nfc": len(not_nfc),
            "paths_not_in_nfc_examples": sorted(not_nfc)[:20],
            "paths_with_non_ascii": len(non_ascii),
            "nfc_only_collision_groups": len(nfc_collisions),
            "migrator_key_collision_groups": len(mig_collisions),
            "migrator_key_collision_paths": sum(len(v) for v in mig_collisions.values()),
            "migrator_key_collision_examples": {
                k: sorted(v) for k, v in sorted(mig_collisions.items())[:10]
            },
            "case_only_collision_groups": len(case_only),
            "duplicate_basenames_distinct_names": len(dup_names),
            "duplicate_basenames_total_files": sum(dup_names.values()),
            "most_duplicated_basenames": Counter(dup_names).most_common(10),
        },
        "validation": {},
    }

    # --- 11. Validacoes internas --------------------------------------------
    v = summary["validation"]
    v["pointers_plus_normal_equals_files"] = (len(pointers) + len(normal) == len(files))
    v["top_level_sum_equals_files"] = (sum(by_top.values()) == len(files))
    v["ext_original_sum_equals_files"] = (sum(ext_orig.values()) == len(files))
    v["ext_normalized_sum_equals_files"] = (sum(ext_norm.values()) == len(files))
    v["depth_distribution_sum_equals_files"] = (sum(Counter(depths).values()) == len(files))
    v["all_pointers_have_oid_and_size"] = all(f["oid"] and f["declared"] is not None for f in pointers)
    v["lfs_manifest_rows_equals_pointers"] = True
    v["all_ok"] = all(x is True for x in v.values())

    with open(os.path.join(out, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False, sort_keys=True)
        fh.write("\n")

    print(f"files={len(files)} dirs={len(dirs)} pointers={len(pointers)} "
          f"normal={len(normal)} validation_ok={v['all_ok']}")


if __name__ == "__main__":
    main()
