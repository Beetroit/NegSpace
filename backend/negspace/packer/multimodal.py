"""Multimodal asset discovery and attachment builder (architecture diagrams & PDFs)."""

from __future__ import annotations

import base64
import os
import re
from collections.abc import Awaitable, Callable
from pathlib import Path

from negspace.packer.token_budget import EXCLUDED_DIRS
from negspace.schemas import MultimodalAssetEntry

IMAGE_EXTS = {
    ".png": "image/png",
    ".webp": "image/webp",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}
DIAGRAM_NAME_RE = re.compile(r"(arch|diagram|flow|system|design)", re.IGNORECASE)
MAX_IMAGES = 6
MAX_IMAGE_BYTES = 3 * 1024 * 1024
MAX_INLINE_IMAGE_BYTES = 2 * 1024 * 1024
MAX_TOTAL_INLINE_BYTES = 20 * 1024 * 1024
MAX_PDFS = 3
MAX_PDF_BYTES = 15 * 1024 * 1024


def _readme_referenced_paths(root_path: Path) -> set[str]:
    refs: set[str] = set()
    for name in ("README.md", "readme.md", "README.MD"):
        readme = root_path / name
        if readme.is_file():
            text = readme.read_text(encoding="utf-8", errors="replace")
            for match in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", text):
                cleaned = match.strip().split()[0].lstrip("./")
                refs.add(cleaned)
    return refs


async def collect_multimodal_assets(
    root_path: Path,
    *,
    upload_fn: Callable[[Path], Awaitable[str]] | None = None,
) -> list[MultimodalAssetEntry]:
    """Discover high-signal diagrams and PDF specs, encoding/uploading within SubQ limits."""
    readme_refs = _readme_referenced_paths(root_path)
    image_candidates: list[tuple[str, Path, int, str]] = []
    pdf_candidates: list[tuple[str, Path, int]] = []

    for dirpath, dirnames, filenames in os.walk(root_path, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDED_DIRS)
        current = Path(dirpath)
        for fname in sorted(filenames):
            fpath = current / fname
            if fpath.is_symlink():
                continue
            rel_posix = fpath.relative_to(root_path).as_posix()
            ext = fpath.suffix.lower()
            size = fpath.stat().st_size

            if ext in IMAGE_EXTS and size <= MAX_IMAGE_BYTES:
                in_docs = rel_posix.lower().startswith("docs/")
                is_named = bool(DIAGRAM_NAME_RE.search(fname))
                if (in_docs and is_named) or (rel_posix in readme_refs) or is_named:
                    image_candidates.append((rel_posix, fpath, size, IMAGE_EXTS[ext]))
            elif ext == ".pdf" and size <= MAX_PDF_BYTES:
                pdf_candidates.append((rel_posix, fpath, size))

    assets: list[MultimodalAssetEntry] = []
    inline_total = 0

    for rel_posix, fpath, size, media_type in image_candidates[:MAX_IMAGES]:
        if size <= MAX_INLINE_IMAGE_BYTES and inline_total + size <= MAX_TOTAL_INLINE_BYTES:
            b64 = base64.b64encode(fpath.read_bytes()).decode("ascii")
            inline_total += size
            assets.append(
                MultimodalAssetEntry(
                    posix_path=rel_posix,
                    media_type=media_type,
                    bytes_size=size,
                    inline_data_uri=f"data:{media_type};base64,{b64}",
                )
            )
        elif upload_fn is not None:
            file_id = await upload_fn(fpath)
            assets.append(
                MultimodalAssetEntry(
                    posix_path=rel_posix,
                    media_type=media_type,
                    bytes_size=size,
                    file_id=file_id,
                )
            )

    for rel_posix, fpath, size in pdf_candidates[:MAX_PDFS]:
        if upload_fn is not None:
            file_id = await upload_fn(fpath)
            assets.append(
                MultimodalAssetEntry(
                    posix_path=rel_posix,
                    media_type="application/pdf",
                    bytes_size=size,
                    file_id=file_id,
                )
            )

    return assets
