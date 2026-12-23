import argparse
import json
import os
import sys
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config.logger import logger
from modeling.artifacts import REQUIRED_METADATA_KEYS, ArtifactRegistry


def _parse_args(argv):
    parser = argparse.ArgumentParser(description="Release one quarantined model artifact.")
    parser.add_argument("--model-type", required=True, help="Model type, e.g. xgboost.")
    parser.add_argument("--symbol", required=True, help="Symbol, e.g. BTC/USDT.")
    parser.add_argument("--timeframe", required=True, help="Timeframe, e.g. 1h.")
    parser.add_argument("--version", required=True, help="Artifact version to promote.")
    parser.add_argument("--artifact-root", default="artifacts", help="Artifact registry root.")
    return parser.parse_args(argv)


def _atomic_write(path: Path, payload: bytes) -> None:
    temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    temporary.write_bytes(payload)
    os.replace(temporary, path)


def _fail(message: str) -> int:
    logger.error(message)
    print(message)
    return 1


def main(argv=None) -> int:
    args = _parse_args(argv)
    if Path(args.version).name != args.version or args.version in ("", ".", ".."):
        return _fail(f"Invalid version: {args.version!r}")
    registry = ArtifactRegistry(args.artifact_root)
    key = f"{args.model_type}:{args.symbol}:{args.timeframe}"
    if registry._quarantine_keys() is None:
        return _fail("Quarantine file is unreadable; nothing was changed.")
    quarantine_path = registry._quarantine_path()
    try:
        payload = json.loads(quarantine_path.read_text(encoding="utf-8"))
        keys = payload["keys"]
        if not isinstance(keys, list) or not all(isinstance(item, str) for item in keys):
            raise TypeError("quarantine keys must be a list of strings")
    except (OSError, TypeError, ValueError, KeyError) as exc:
        return _fail(f"Quarantine file is unreadable ({exc}); nothing was changed.")
    if key.lower() not in {item.lower() for item in keys}:
        return _fail(f"Model {key} is not quarantined; nothing was changed.")
    try:
        directory = registry.version_dir(args.model_type, args.symbol, args.timeframe, args.version)
    except FileNotFoundError:
        return _fail(f"Artifact version does not exist: {args.version}; nothing was changed.")
    metadata_path = directory / "metadata.json"
    if not metadata_path.exists():
        return _fail(f"Artifact metadata missing: {metadata_path}; nothing was changed.")
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return _fail(f"Artifact metadata unreadable ({exc}); nothing was changed.")
    if not isinstance(metadata, dict):
        return _fail("Artifact metadata is not an object; nothing was changed.")
    missing = [name for name in REQUIRED_METADATA_KEYS if not metadata.get(name)]
    if missing:
        return _fail(f"Artifact metadata missing required keys: {missing}; nothing was changed.")
    if metadata.get("version") not in (None, args.version):
        return _fail("Artifact metadata version mismatch; nothing was changed.")
    expected_hashes = metadata.get("files_sha256")
    if not isinstance(expected_hashes, dict) or not expected_hashes:
        return _fail("Artifact has no file hashes; nothing was changed.")
    for name, digest in expected_hashes.items():
        candidate = directory / name
        if not candidate.is_file() or sha256(candidate.read_bytes()).hexdigest() != digest:
            return _fail(f"Artifact file hash mismatch for {name}; nothing was changed.")
    pointer = registry.model_dir(args.model_type, args.symbol, args.timeframe) / "current.json"
    previous_pointer = pointer.read_bytes() if pointer.exists() else None
    remaining = [item for item in keys if item.lower() != key.lower()]
    try:
        _atomic_write(pointer, json.dumps({"version": args.version}, indent=2).encode("utf-8"))
        _atomic_write(
            quarantine_path,
            (json.dumps({"keys": remaining}, indent=2) + "\n").encode("utf-8"),
        )
    except OSError as exc:
        try:
            if previous_pointer is None:
                pointer.unlink(missing_ok=True)
            else:
                _atomic_write(pointer, previous_pointer)
        except OSError:
            pass
        return _fail(f"Release failed ({exc}); pointer restored, quarantine unchanged.")
    logger.info(f"Released quarantine for {key}; current version is {args.version}.")
    print(f"Released quarantine for {key}; current version is {args.version}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
