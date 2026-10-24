"""PDF and image evidence: text extraction (pdftotext / OCR) plus a generic parser.

OCR text is cached under ``code/cache/ocr`` keyed by the file content hash so
reruns are fast and offline. RapidOCR is optional; if it is missing and no
cached text exists the image yields no observations.
"""
from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
from pathlib import Path

CACHE_DIR = Path(__file__).resolve().parents[2] / "cache" / "ocr"


def pdf_text(path: Path) -> str:
    exe = shutil.which("pdftotext")
    if exe:
        try:
            return subprocess.run([exe, "-layout", str(path), "-"], capture_output=True,
                                  text=True, timeout=60, check=True).stdout
        except (subprocess.SubprocessError, OSError):
            pass
    try:  # optional pure-python fallback
        from pypdf import PdfReader  # type: ignore

        return "\n".join(p.extract_text() or "" for p in PdfReader(str(path)).pages)
    except Exception:
        return ""


_OCR = None


def _ocr_engine():
    global _OCR
    if _OCR is None:
        try:
            from rapidocr_onnxruntime import RapidOCR  # type: ignore

            _OCR = RapidOCR()
        except Exception:
            _OCR = False
    return _OCR


def image_text(path: Path) -> str:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:20]
    cached = CACHE_DIR / f"{path.stem}.{digest}.txt"
    if cached.exists():
        return cached.read_text(encoding="utf-8")
    eng = _ocr_engine()
    if not eng:
        return ""
    result, _ = eng(str(path))
    items = []
    for box, text, _conf in result or []:
        ys = [p[1] for p in box]
        xs = [p[0] for p in box]
        items.append((round(sum(ys) / len(ys) / 12), min(xs), text))
    items.sort()
    lines: list[str] = []
    row = None
    for r, _x, t in items:
        if r != row:
            lines.append(t)
            row = r
        else:
            lines[-1] += "  " + t
    text = "\n".join(lines)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cached.write_text(text, encoding="utf-8")
    return text


# --------------------------------------------------------------- doc parsing
from ..identity import EMAIL_RE, USER_RE, norm_email, norm_phone  # noqa: E402
from .model import Obs, RESOURCE_RE, kind_of_resource, system_of_kind  # noqa: E402

PHONE_RE = re.compile(r"\+\d[\d ()\-]{7,}\d")


def parse_doc_text(file_id: str, text: str, captured_at, links: dict, *, is_pdf: bool,
                   known_emails: frozenset | set = frozenset()) -> list[Obs]:
    """Turn OCR / pdftotext output into observations.

    ``links`` maps resource_id -> dict(emails, users, label, time) taken from the
    data-catalog LINK_RESOURCE_IDENTITY activity rows (a claim, but it names the
    exact resource shown on screen).
    """
    lines = text.splitlines()
    lowered = text.lower()
    found: dict[str, set[int]] = {}
    for i, line in enumerate(lines):
        for rid in RESOURCE_RE.findall(line):
            found.setdefault(rid, set()).add(i)
    for rid, link in links.items():
        label = link.get("label") or ""
        if rid in found:
            continue
        if label and label != rid and label.lower() in lowered:
            idx = {i for i, ln in enumerate(lines) if label.lower() in ln.lower()}
            found[rid] = idx
    out: list[Obs] = []
    for rid, idxs in found.items():
        kind = kind_of_resource(rid)
        if kind is None:
            continue
        sysid = system_of_kind(kind) if kind != "support_attachment" else "support_platform"
        if kind == "object":
            sysid = "object_storage"
        if kind == "support_message" and is_pdf and re.search(r"attachment|file\s", lowered):
            kind = "support_attachment"
        o = Obs(file_id=file_id, resource_id=rid, kind=kind, system_id=sysid,
                observed_at=captured_at, store="pdf" if is_pdf else "image")
        o.fields["exists"] = True
        ctx = " ".join(lines[i] for i in idxs)
        if len(found) == 1:
            # a single-record document (e.g. a ticket PDF): every identifier on the
            # page describes that record, even when printed on another line
            ctx = text
        for e in EMAIL_RE.findall(ctx):
            o.emails.add(norm_email(e))
        for u in USER_RE.findall(ctx):
            o.users.add(u)
        for p in PHONE_RE.findall(ctx):
            o.phones.add(norm_phone(p))
        link = links.get(rid)
        # The catalog link only fills in what the page does not show; if the
        # page names a different *known* person the page wins (activity is a
        # claim).  A page persona that is nobody in the identity table (a
        # template placeholder) cannot contradict the link.
        clash = {e for e in o.emails if e in known_emails} - set(link.get("emails", ())) if link else set()
        if link and not clash:
            o.emails |= set(link.get("emails", ()))
            o.users |= set(link.get("users", ()))
        o.fields["_text"] = ctx
        window = " ".join(lines[max(0, min(idxs) - 2): max(idxs) + 3])
        if kind == "analytics":
            o.fields["identifiable"] = bool(o.emails or o.phones)
        elif kind == "support_message":
            o.fields["identifiable"] = bool(o.emails or EMAIL_RE.search(window)) or "customer" in window.lower()
        elif kind == "tombstone":
            o.fields["identifiable"] = bool(o.emails)
        elif kind == "connector":
            o.fields["enabled"] = not re.search(r"disabled|paused|stopped", window, re.I)
        elif kind == "backup":
            o.fields["restore_allowed"] = not re.search(r"blocked|restore\s+denied|deletion\s+block", window, re.I)
        out.append(o)
    return out
