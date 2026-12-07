"""PylotOS `.ppkg` (`pylot-app-v2`) package packer and unpacker (`pylotos_sim.pkg`)."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

_SKIP_NAMES = {"__pycache__", ".git", ".DS_Store", ".bak", ".meta", ".tmp"}


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().lower()


def _validate_rel(rel_path: str) -> str:
    raw = str(rel_path or "").strip().replace("\\", "/")
    if not raw or raw.startswith("/") or ":" in raw or "\x00" in raw:
        raise ValueError(f"Invalid relative package path: {rel_path!r}")
    segs = [s for s in raw.split("/") if s]
    if not segs or len(segs) > 3:
        raise ValueError(f"Package path must have 1-3 segments: {rel_path!r}")
    for seg in segs:
        if seg in (".", "..") or seg.startswith("."):
            raise ValueError(f"Forbidden package path segment: {seg!r}")
    return "/".join(segs)


def pack_app_dir(
    app_dir: str | Path,
    out_path: str | Path | None = None,
    *,
    include_design: bool = False,
) -> dict[str, Any]:
    """Bundle a modular PylotOS app directory into a `pylot-app-v2` `.ppkg` package dict."""
    root = Path(app_dir).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"App directory not found: {root}")

    manifest: dict[str, Any] = {}
    manifest_file = root / "manifest.json"
    if manifest_file.is_file():
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))

    files_map: dict[str, dict[str, str]] = {}
    detected_screens: list[str] = []
    has_style = (root / "style.pcss").is_file()

    for cur_dir, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_NAMES and not d.startswith("."))
        rel_dir = Path(cur_dir).resolve().relative_to(root)
        if len(rel_dir.parts) >= 3:
            dirnames[:] = []
        for fname in sorted(filenames):
            if fname in _SKIP_NAMES or fname.startswith("."):
                continue
            if fname.endswith(".ppkg") or fname.endswith(".pylot-app.json") or fname.endswith(".pyc"):
                continue
            if not include_design and fname == "ui.design.json":
                continue
            fpath = Path(cur_dir) / fname
            rel = (rel_dir / fname).as_posix() if str(rel_dir) != "." else fname
            clean_rel = _validate_rel(rel)
            raw = fpath.read_bytes()
            files_map[clean_rel] = {
                "content": raw.decode("utf-8"),
                "sha256": _sha256_bytes(raw),
            }
            if clean_rel.startswith("screens/") and clean_rel.endswith(".py") and fname != "__init__.py":
                detected_screens.append(Path(fname).stem)

    if not files_map:
        raise ValueError(f"App directory {root} contains no packable files")

    app_id = str(manifest.get("id") or root.name).strip()
    pkg: dict[str, Any] = {
        "format": "pylot-app-v2",
        "schema": 2,
        "id": app_id,
        "name": str(manifest.get("name") or app_id),
        "version": str(manifest.get("version") or "0.1.0"),
        "description": str(manifest.get("description") or ""),
        "author": str(manifest.get("author") or ""),
        "entry": str(manifest.get("entry") or "main.py"),
        "screens": list(manifest.get("screens") or detected_screens),
        "style": str(manifest.get("style") or ("style.pcss" if has_style else "")),
        "requires_caps": list(manifest.get("requires_caps") or []),
        "requires_modules": list(manifest.get("requires_modules") or []),
        "autostart": bool(manifest.get("autostart", False)),
        "files": files_map,
    }

    if out_path is not None:
        dest = Path(out_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(pkg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return pkg


def unpack_ppkg(ppkg_path: str | Path, dest_dir: str | Path) -> list[Path]:
    """Verify SHA-256 checksums and extract a `.ppkg` (`pylot-app-v1`/`v2`) archive into `dest_dir`."""
    raw_doc = json.loads(Path(ppkg_path).read_text(encoding="utf-8"))
    if not isinstance(raw_doc, dict) or raw_doc.get("format") not in ("pylot-app-v1", "pylot-app-v2"):
        raise ValueError("Unsupported .ppkg format (expected 'pylot-app-v1' or 'pylot-app-v2')")

    files = raw_doc.get("files")
    if isinstance(files, list):
        items = [(entry.get("path"), entry) for entry in files if isinstance(entry, dict)]
    elif isinstance(files, dict):
        items = list(files.items())
    else:
        raise ValueError("Package contains no files")

    out_root = Path(dest_dir).resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for raw_name, fspec in items:
        clean_rel = _validate_rel(str(raw_name))
        if isinstance(fspec, dict):
            data = str(fspec.get("content", "")).encode("utf-8")
            exp_sha = str(fspec.get("sha256", "") or "").strip().lower()
            if exp_sha and _sha256_bytes(data) != exp_sha:
                raise ValueError(f"SHA-256 mismatch extracting {clean_rel}")
        else:
            data = str(fspec).encode("utf-8")
        target = (out_root / clean_rel).resolve()
        target.relative_to(out_root)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        written.append(target)

    return written
