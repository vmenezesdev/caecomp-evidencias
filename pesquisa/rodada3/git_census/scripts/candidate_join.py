#!/usr/bin/env python3
"""
Junta o manifesto da origem (source_manifest.csv) com os candidatos produzidos
pelo replay do pipeline, produzindo a tabela que a PROXIMA rodada usara para
reconciliar contra OriginalPath do Notion.

A juncao usa a CHAVE DO MIGRADOR (NFC + separadores normalizados + lowercase),
nao o caminho bruto: o repo2notion emite caminhos normalizados em NFC, enquanto
o Git preserva a forma original (32 caminhos do acervo nao estao em NFC). Uma
juncao por string bruta falha em 19 candidatos.

Uso:
    python3 candidate_join.py --manifest source_manifest.csv \
        --candidates pipeline_replay_d7f8e7a_candidates.csv --out candidate_join.csv
"""

import argparse
import csv
import json
import re
import unicodedata
from collections import defaultdict

NOTION_MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024  # src/notion/upload.ts


def migrator_key(p):
    return re.sub(r"/+", "/", unicodedata.normalize("NFC", p).replace("\\", "/")).lower()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--candidates", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--summary-out")
    args = ap.parse_args()

    man = defaultdict(list)
    with open(args.manifest, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            man[r["normalized_path"]].append(r)

    with open(args.candidates, encoding="utf-8") as fh:
        cands = list(csv.DictReader(fh))

    unmatched = []
    rows = []
    for c in cands:
        k = migrator_key(c["path"])
        m = man.get(k)
        if not m:
            unmatched.append(c["path"])
            continue
        m = m[0]
        is_lfs = m["is_lfs_pointer"] == "1"
        physical = int(m["lfs_declared_size"]) if is_lfs else int(m["git_blob_size"])
        rows.append({
            "normalized_path": k,
            "git_path": m["path"],
            "candidate_path": c["path"],
            "top_level_directory": m["top_level_directory"],
            "depth": m["depth"],
            "extension_normalized": m["extension_normalized"],
            "is_lfs_pointer": int(is_lfs),
            "physical_size_bytes": physical,
            "physical_size_source": "lfs_declared" if is_lfs else "git_blob",
            "exceeds_notion_attachment_limit": int(physical > NOTION_MAX_ATTACHMENT_BYTES),
            "rule_score": c["rule_score"],
            "ai_required": c["ai_required"],
            "classification": c["classification"],
        })

    rows.sort(key=lambda r: r["normalized_path"])
    with open(args.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

    good = [r for r in rows if r["classification"] == "deterministic_good"]
    summary = {
        "candidates_total": len(cands),
        "joined": len(rows),
        "unmatched_after_normalization": len(unmatched),
        "unmatched_examples": sorted(unmatched)[:10],
        "candidates_that_are_lfs_pointers": sum(r["is_lfs_pointer"] for r in rows),
        "candidates_physical_bytes": sum(r["physical_size_bytes"] for r in rows),
        "candidates_over_notion_attachment_limit":
            sum(r["exceeds_notion_attachment_limit"] for r in rows),
        "deterministic_good": {
            "count": len(good),
            "lfs_pointers": sum(r["is_lfs_pointer"] for r in good),
            "physical_bytes": sum(r["physical_size_bytes"] for r in good),
            "over_notion_attachment_limit":
                sum(r["exceeds_notion_attachment_limit"] for r in good),
        },
        "notion_max_attachment_bytes": NOTION_MAX_ATTACHMENT_BYTES,
    }
    if args.summary_out:
        with open(args.summary_out, "w", encoding="utf-8") as fh:
            json.dump(summary, fh, indent=2, ensure_ascii=False, sort_keys=True)
            fh.write("\n")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
