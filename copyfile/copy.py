"""Export the YujTrade source tree into one token-efficient AI review bundle.

The bundle is a single text file (``copyfile/full-trade.txt`` by default)
meant to be pasted into an AI agent. Metadata is exact but stated once:

- a TSV manifest (short sha256, lines, bytes, path) is the only index;
- per-file headers carry just path, language, line count and short hash;
- sha256 is over the raw file bytes; bundled content is LF-normalized;
- a directory-count summary replaces the full tree (paths are in the manifest);
- no timestamps: provenance is the git HEAD commit instead, so the same
  tree produces byte-identical output.

Candidates come from ``git ls-files`` when git is available, which keeps
untracked local files (``.env``, ``config.json``, ``docs/local/`` audits,
runtime data) out of the bundle by construction. A directory walk is the
fallback. Secrets are never read. Binary or oversized files are listed as
skipped/truncated instead of being silently dropped.

Usage:
    python copyfile/copy.py [--root .] [--output path] [--max-file-bytes N]
                            [--no-tests] [--no-docs]
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import hashlib
import os
import subprocess
import sys
from collections import Counter

SOURCE_DIRS = {
    "app",
    "analysis",
    "application",
    "backtesting",
    "common",
    "config",
    "data",
    "domain",
    "features",
    "modeling",
    "services",
    "strategy",
    "trading",
    "utils",
    "scripts",
    "tests",
}

EXTRA_DIRS = {"docs", ".github/workflows"}

ROOT_FILES = {
    "main.py",
    "pyproject.toml",
    "requirements.txt",
    "indicator_weights.json",
    "symbols.txt",
    "README.md",
    "CLAUDE.md",
    "AGENTS.md",
    "LICENSE",
    "Dockerfile",
    ".dockerignore",
    ".gitignore",
    ".gitattributes",
    ".pre-commit-config.yaml",
}

INCLUDE_EXTS = {
    ".py": "python",
    ".md": "markdown",
    ".txt": "text",
    ".json": "json",
    ".toml": "toml",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".ini": "ini",
    ".cfg": "cfg",
    ".env.example": "env-example",
    ".sh": "shell",
    ".sql": "sql",
}

INCLUDE_BASENAMES = {
    "dockerfile",
    "makefile",
    "license",
    "requirements.txt",
    ".dockerignore",
    ".gitignore",
    ".gitattributes",
}

IGNORE_DIRS = {
    "__pycache__",
    ".git",
    ".vscode",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "venv",
    "env",
    "Main",
    "skills",
    "copyfile",
    "logs",
    "runs",
    "models",
    "openspec",
    "yujtrade.egg-info",
    "htmlcov",
    ".tox",
    ".nox",
    ".hypothesis",
    ".ipynb_checkpoints",
}

IGNORE_PATTERNS = (
    "*.pyc",
    "*.pyo",
    "*.pyd",
    "*.so",
    "*.pkl",
    "*.db",
    "*.sqlite3*",
    "*.keras",
    "*.h5",
    "*.pt",
    "*.pth",
    "*.bin",
    "*.onnx",
    "*.egg",
    "*.whl",
    "*.log",
    "docs/local/*",
    "copyfile/full-trade.txt",
)

SECRET_PATTERNS = (".env", "secret.salt", "*.pem", "*.key", "*.p12", "*.pfx")

MAX_FILE_BYTES = 512_000
SELF_REL = "copyfile/copy.py"


def _is_secret(posix_rel: str) -> bool:
    base = posix_rel.rsplit("/", 1)[-1]
    return any(fnmatch.fnmatch(base, pat) for pat in SECRET_PATTERNS)


def _is_ignored(posix_rel: str) -> bool:
    if posix_rel == SELF_REL:
        return False
    parts = posix_rel.split("/")
    if any(part in IGNORE_DIRS for part in parts[:-1]):
        return True
    return any(fnmatch.fnmatch(posix_rel, pat) for pat in IGNORE_PATTERNS)


def _language_for(posix_rel: str) -> str | None:
    base = posix_rel.rsplit("/", 1)[-1].lower()
    if base == "dockerfile":
        return "dockerfile"
    if base in INCLUDE_BASENAMES:
        return "config" if base.startswith(".") else "text"
    _, dot, ext = base.rpartition(".")
    if not dot:
        return "text"
    return INCLUDE_EXTS.get("." + ext)


def _in_scope(posix_rel: str, exclude: frozenset[str] = frozenset()) -> bool:
    if posix_rel.split("/", 1)[0] in exclude:
        return False
    if posix_rel == SELF_REL or posix_rel in ROOT_FILES:
        return True
    return any(
        posix_rel == top or posix_rel.startswith(top + "/") for top in SOURCE_DIRS | EXTRA_DIRS
    )


def _tracked_files(root: str) -> list[str] | None:
    try:
        result = subprocess.run(
            ["git", "-C", root, "ls-files"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0 or not result.stdout.strip():
        return None
    return [line.strip().replace(os.sep, "/") for line in result.stdout.splitlines()]


def _walk_candidates(root: str) -> list[str]:
    rels: list[str] = []
    for top in sorted(SOURCE_DIRS | EXTRA_DIRS):
        top_abs = os.path.join(root, *top.split("/"))
        if not os.path.isdir(top_abs):
            continue
        for folder, dirs, files in os.walk(top_abs):
            dirs[:] = sorted(d for d in dirs if d not in IGNORE_DIRS)
            for name in sorted(files):
                rel = os.path.relpath(os.path.join(folder, name), root).replace(os.sep, "/")
                rels.append(rel)
    for name in sorted(ROOT_FILES):
        if os.path.isfile(os.path.join(root, name)):
            rels.append(name)
    rels.append(SELF_REL)
    return rels


def _candidate_rels(root: str, exclude: frozenset[str] = frozenset()) -> list[str]:
    tracked = _tracked_files(root)
    if tracked is not None:
        rels = [rel for rel in tracked if _in_scope(rel, exclude)]
        if SELF_REL not in rels and "copyfile" not in exclude:
            rels.append(SELF_REL)
        return sorted(set(rels))
    walked = _walk_candidates(root)
    return sorted({rel for rel in walked if rel.split("/", 1)[0] not in exclude})


def _read_bundle_file(abs_path: str, cap: int) -> dict | None:
    hasher = hashlib.sha256()
    chunks: list[bytes] = []
    captured = 0
    total = 0
    try:
        with open(abs_path, "rb") as fh:
            while True:
                chunk = fh.read(262144)
                if not chunk:
                    break
                hasher.update(chunk)
                total += len(chunk)
                if captured < cap:
                    take = chunk[: cap - captured]
                    chunks.append(take)
                    captured += len(take)
    except OSError:
        return None
    raw = b"".join(chunks)
    if b"\x00" in raw:
        return {"binary": True, "sha256": hasher.hexdigest(), "bytes": total}
    notices: list[str] = []
    try:
        content = raw.decode("utf-8")
    except UnicodeDecodeError:
        content = raw.decode("utf-8", errors="replace")
        notices.append("decoded with replacement chars (not valid utf-8)")
    truncated = total > cap
    if truncated:
        notices.append(f"truncated at {cap} of {total} bytes")
    content = content.replace("\r\n", "\n").replace("\r", "\n")
    return {
        "binary": False,
        "sha256": hasher.hexdigest(),
        "bytes": total,
        "content": content,
        "notice": "; ".join(notices),
        "truncated": truncated,
    }


def _python_structure(content: str) -> dict:
    info: dict = {"docstring": "", "imports": [], "defines": []}
    try:
        tree = ast.parse(content)
    except (SyntaxError, ValueError):
        return info
    doc = ast.get_docstring(tree)
    if doc:
        info["docstring"] = " ".join(doc.split())[:200]
    for node in tree.body:
        if isinstance(node, ast.Import):
            info["imports"].extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            prefix = "." * node.level + (node.module or "")
            info["imports"].extend(
                f"{prefix}.{alias.name}" if prefix else alias.name for alias in node.names
            )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = [a.arg for a in (*node.args.posonlyargs, *node.args.args)]
            if node.args.vararg is not None:
                args.append("*" + node.args.vararg.arg)
            args.extend(a.arg for a in node.args.kwonlyargs)
            if node.args.kwarg is not None:
                args.append("**" + node.args.kwarg.arg)
            info["defines"].append(f"def {node.name}({', '.join(args)})"[:90])
        elif isinstance(node, ast.ClassDef):
            bases = [
                getattr(base, "id", None) or getattr(base, "attr", None) or type(base).__name__
                for base in node.bases
            ]
            suffix = f"({', '.join(bases)})" if bases else ""
            info["defines"].append(f"class {node.name}{suffix}"[:90])
    seen: set[str] = set()
    info["imports"] = [i for i in info["imports"] if not (i in seen or seen.add(i))][:24]
    info["defines"] = info["defines"][:40]
    return info


def _git_info(root: str) -> dict | None:
    def _run(*args: str) -> str:
        result = subprocess.run(
            ["git", "-C", root, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,
        )
        return result.stdout.strip() if result.returncode == 0 else ""

    try:
        commit = _run("rev-parse", "HEAD")
        if not commit:
            return None
        branch = _run("branch", "--show-current") or "detached"
        dirty = len([line for line in _run("status", "--porcelain").splitlines() if line])
        return {"commit": commit, "branch": branch, "dirty": dirty}
    except (OSError, subprocess.SubprocessError):
        return None


def _collect(root: str, cap: int, exclude: frozenset[str] = frozenset()) -> dict:
    files: list[dict] = []
    secrets: list[str] = []
    binaries: list[str] = []
    truncated: list[str] = []
    rejected = 0
    for rel in _candidate_rels(root, exclude):
        if _is_secret(rel):
            secrets.append(rel)
            continue
        language = _language_for(rel)
        if language is None or _is_ignored(rel):
            rejected += 1
            continue
        abs_path = os.path.join(root, *rel.split("/"))
        if not os.path.isfile(abs_path):
            rejected += 1
            continue
        read = _read_bundle_file(abs_path, cap)
        if read is None:
            rejected += 1
            continue
        if read["binary"]:
            binaries.append(rel)
            continue
        content = read["content"]
        entry = {
            "rel": rel,
            "language": language,
            "bytes": read["bytes"],
            "lines": content.count("\n") + (1 if content and not content.endswith("\n") else 0),
            "sha256": read["sha256"],
            "short_hash": read["sha256"][:12],
            "content": content,
            "notice": read["notice"],
            "py": _python_structure(content) if language == "python" else None,
        }
        if read["truncated"]:
            truncated.append(rel)
        files.append(entry)
    files.sort(key=lambda e: e["rel"])
    return {
        "files": files,
        "secrets": sorted(secrets),
        "binaries": sorted(binaries),
        "truncated": sorted(truncated),
        "rejected": rejected,
    }


def build_bundle(
    root_path: str,
    output_file: str | None = None,
    max_file_bytes: int = MAX_FILE_BYTES,
    exclude: frozenset[str] = frozenset(),
) -> dict:
    root = os.path.abspath(root_path)
    script_dir = os.path.dirname(os.path.abspath(__file__))
    output_file = output_file or os.path.join(script_dir, "full-trade.txt")
    collected = _collect(root, max_file_bytes, exclude)
    files = collected["files"]
    total_lines = sum(f["lines"] for f in files)
    total_bytes = sum(f["bytes"] for f in files)
    total_chars = sum(len(f["content"]) for f in files)
    by_lang: dict[str, int] = {}
    for f in files:
        by_lang[f["language"]] = by_lang.get(f["language"], 0) + 1
    by_dir: Counter[str] = Counter(
        f["rel"].rsplit("/", 1)[0] if "/" in f["rel"] else "." for f in files
    )
    git_info = _git_info(root)

    with open(output_file, "w", encoding="utf-8", newline="\n") as out:
        out.write("# YujTrade source bundle (single file, for AI review)\n")
        if git_info is not None:
            git_line = (
                f"# Git: {git_info['commit']} branch={git_info['branch']} "
                f"dirty={git_info['dirty']}\n"
            )
            out.write(git_line)
        out.write(
            f"# Files: {len(files)} | Lines: {total_lines} | Bytes: {total_bytes} "
            f"| Approx tokens: ~{total_chars // 4} (content chars / 4)\n"
        )
        out.write("# Paths are posix-style and relative to the project root.\n")
        out.write("# Manifest sha256 is over the raw file bytes; content below is LF-normalized.\n")
        out.write("# Per-file headers: === index/total path | language | lines | sha12 ===\n")
        out.write("# Python imports/defs lines are an index only; the body is the truth.\n")
        if exclude:
            out.write(f"# Excluded by flag: {', '.join(sorted(exclude))}\n")
        out.write("\n## MANIFEST sha12<TAB>lines<TAB>bytes<TAB>path\n")
        for f in files:
            out.write(f"{f['short_hash']}\t{f['lines']}\t{f['bytes']}\t{f['rel']}\n")
        out.write("\n## DIRECTORIES files-per-directory\n")
        for directory in sorted(by_dir):
            out.write(f"# {directory}: {by_dir[directory]}\n")
        out.write("\n## LANGUAGE BREAKDOWN\n")
        for lang in sorted(by_lang):
            out.write(f"# {lang}: {by_lang[lang]}\n")
        out.write(
            f"# Policy-rejected tracked files (binary-ext / ignored): {collected['rejected']}\n"
        )
        if collected["secrets"]:
            out.write("# Secret files excluded (never read):\n")
            for rel in collected["secrets"]:
                out.write(f"#   {rel}\n")
        if collected["binaries"]:
            out.write(f"# Binary files skipped ({len(collected['binaries'])}):\n")
            for rel in collected["binaries"][:50]:
                out.write(f"#   {rel}\n")
        if collected["truncated"]:
            out.write(f"# Truncated files ({len(collected['truncated'])}):\n")
            for rel in collected["truncated"]:
                out.write(f"#   {rel}\n")
        for i, f in enumerate(files, 1):
            out.write(
                f"\n=== {i}/{len(files)} {f['rel']} | {f['language']} "
                f"| {f['lines']} lines | {f['short_hash']} ===\n"
            )
            if f["py"]:
                if f["py"]["docstring"]:
                    out.write(f"# doc: {f['py']['docstring']}\n")
                if f["py"]["imports"]:
                    out.write(f"# imports: {', '.join(f['py']['imports'])}\n")
                if f["py"]["defines"]:
                    out.write(f"# defs: {', '.join(f['py']['defines'])}\n")
            if f["notice"]:
                out.write(f"# NOTICE: {f['notice']}\n")
            out.write(f["content"])
            if f["content"] and not f["content"].endswith("\n"):
                out.write("\n")
        out.write(
            f"\n# SUMMARY files={len(files)} lines={total_lines} bytes={total_bytes} "
            f"secrets_excluded={len(collected['secrets'])} "
            f"binaries_skipped={len(collected['binaries'])} "
            f"truncated={len(collected['truncated'])} rejected={collected['rejected']}\n"
        )

    summary = {
        "output": output_file,
        "files": len(files),
        "lines": total_lines,
        "bytes": total_bytes,
        "approx_tokens": total_chars // 4,
        "by_language": by_lang,
        "secrets_excluded": collected["secrets"],
        "binaries_skipped": len(collected["binaries"]),
        "truncated": collected["truncated"],
        "rejected": collected["rejected"],
        "excluded": sorted(exclude),
        "git": git_info,
    }
    print(f"[OK] Saved: {output_file}")
    print(f"[INFO] Files: {len(files)} | Lines: {total_lines} | Bytes: {total_bytes}")
    print(f"[INFO] By language: {by_lang}")
    print(
        f"[INFO] Secrets excluded: {len(collected['secrets'])} | "
        f"Binaries skipped: {len(collected['binaries'])} | "
        f"Truncated: {len(collected['truncated'])} | Rejected: {collected['rejected']}"
    )
    return summary


def save_all_project_code(
    root_path: str, output_file: str | None = None, exclude: frozenset[str] = frozenset()
) -> dict:
    return build_bundle(root_path, output_file, exclude=exclude)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bundle source into one AI-reviewable file.")
    parser.add_argument("--root", default=None, help="Project root (default: parent of copyfile/).")
    parser.add_argument("--output", default=None, help="Output bundle path.")
    parser.add_argument(
        "--max-file-bytes",
        type=int,
        default=MAX_FILE_BYTES,
        help="Per-file content cap (bytes); larger files are truncated with a notice.",
    )
    parser.add_argument("--no-tests", action="store_true", help="Exclude the tests/ tree.")
    parser.add_argument("--no-docs", action="store_true", help="Exclude the docs/ tree.")
    args = parser.parse_args(argv)
    root = args.root or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    exclude = frozenset(
        name for name, enabled in (("tests", args.no_tests), ("docs", args.no_docs)) if enabled
    )
    build_bundle(root, args.output, args.max_file_bytes, exclude)
    return 0


if __name__ == "__main__":
    sys.exit(main())
