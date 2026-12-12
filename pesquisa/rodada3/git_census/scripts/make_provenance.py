#!/usr/bin/env python3
"""Gera provenance.json: ambiente, revisoes, comandos e SHA-256 dos artefatos."""

import argparse
import datetime
import hashlib
import json
import os
import platform
import subprocess


def sh(args, cwd=None):
    try:
        return subprocess.run(
            args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True
        ).stdout.decode().strip()
    except Exception:
        return None


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--r2n", required=True)
    ap.add_argument("--commit", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    out = args.out
    artifacts = {}
    for name in sorted(os.listdir(out)):
        p = os.path.join(out, name)
        if os.path.isfile(p) and name != "provenance.json":
            artifacts[name] = {"sha256": sha256(p), "bytes": os.path.getsize(p)}
    scripts_dir = os.path.join(out, "scripts")
    if os.path.isdir(scripts_dir):
        for name in sorted(os.listdir(scripts_dir)):
            p = os.path.join(scripts_dir, name)
            if os.path.isfile(p):
                artifacts[f"scripts/{name}"] = {
                    "sha256": sha256(p), "bytes": os.path.getsize(p)
                }

    prov = {
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc)
            .replace(microsecond=0).isoformat(),
        "sources": {
            "acervo": {
                "repo": "https://github.com/CAECOMP/provas",
                "commit": sh(["git", "rev-parse", args.commit], cwd=args.repo),
                "commit_date": sh(
                    ["git", "show", "-s", "--format=%cI", args.commit], cwd=args.repo),
                "clone_mode": "GIT_LFS_SKIP_SMUDGE=1 (objetos LFS NAO materializados)",
            },
            "migrador": {
                "repo": "https://github.com/vmenezesdev/repo2notion",
                "revisions_analysed": {
                    "d7f8e7a65f9bbdd4f181fe9feedf6780658257b9": sh(
                        ["git", "show", "-s", "--format=%cI",
                         "d7f8e7a65f9bbdd4f181fe9feedf6780658257b9"], cwd=args.r2n),
                    "7790f999202d91072f3858fb1725ea2a031e462a": sh(
                        ["git", "show", "-s", "--format=%cI",
                         "7790f999202d91072f3858fb1725ea2a031e462a"], cwd=args.r2n),
                    "04b9bccd9a6274fa2e448fee9f4381b64d530ecc": sh(
                        ["git", "show", "-s", "--format=%cI",
                         "04b9bccd9a6274fa2e448fee9f4381b64d530ecc"], cwd=args.r2n),
                },
            },
        },
        "environment": {
            "git": sh(["git", "--version"]),
            "git_lfs": sh(["git", "lfs", "version"]),
            "python": platform.python_version(),
            "node": sh(["node", "--version"]),
            "tsx": "4.21.0 (devDependency declarada pelo repo2notion)",
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "guarantees": [
            "nenhuma escrita no Notion; exportToNotion nunca importado nem chamado",
            "nenhuma chamada a modelo de IA; callLLM substituido por stub local",
            "nenhum objeto Git LFS baixado; analise feita sobre ponteiros",
            "os repositorios CAECOMP/provas e repo2notion nao foram modificados",
        ],
        "commands": [
            "GIT_LFS_SKIP_SMUDGE=1 git clone https://github.com/CAECOMP/provas provas-src",
            f"git -C provas-src checkout {args.commit}",
            "git clone https://github.com/vmenezesdev/repo2notion",
            "python3 scripts/census.py --repo provas-src --commit <commit> --out <out>",
            "GIT_LFS_SKIP_SMUDGE=1 git -C provas-src -c filter.lfs.smudge= "
            "-c filter.lfs.process= -c filter.lfs.required=false archive <commit> | tar -x -C tree",
            "node --import <tsx-loader> scripts/pipeline_replay.mts repo2notion tree <out.json>",
            "python3 scripts/candidate_join.py --manifest source_manifest.csv "
            "--candidates pipeline_replay_d7f8e7a_candidates.csv --out candidate_join.csv",
            "scripts/run_all.sh <workdir> <outdir>   # executa tudo acima",
        ],
        "artifacts_sha256": artifacts,
    }

    with open(os.path.join(out, "provenance.json"), "w", encoding="utf-8") as fh:
        json.dump(prov, fh, indent=2, ensure_ascii=False, sort_keys=True)
        fh.write("\n")
    print(f"provenance.json: {len(artifacts)} artefatos registrados")


if __name__ == "__main__":
    main()
