"""Decide whether a request is actually a deletion request (multilingual, rule based)."""
from __future__ import annotations

import re

# deletion verbs / nouns in the languages seen in the requests
DELETE_WORDS = [
    # English
    r"delet\w*", r"eras\w*", r"remov\w*", r"clos(?:e|ing|ure)\b", r"terminat\w*", r"wipe\w*", r"purg\w*",
    r"forgotten", r"right to be forgotten", r"destro\w*",
    # Spanish / Portuguese / Italian
    r"eliminaci\w+", r"eliminar\w*", r"elimin\w+", r"borr\w+", r"exclus[ãa]o", r"exclu\w+", r"apag\w+",
    r"cancellazion\w+", r"cancellar\w*", r"rimozion\w+", r"rimuov\w*",
    # French
    r"suppression", r"supprim\w+", r"effac\w+",
    # German / Dutch
    r"l[öo]sch\w+", r"entfern\w+", r"verwijder\w*",
    # CJK
    r"삭제", r"탈퇴", r"削除", r"退会", r"删除", r"刪除", r"注销", r"註銷",
    # Russian / Turkish / Arabic / Hindi (best effort)
    r"удал\w+", r"sil(?:in|me|mek)\w*", r"حذف", r"हटा\w*|मिटा\w*",
]
DELETE_RE = re.compile("|".join(f"(?:{w})" for w in DELETE_WORDS), re.I)

NEGATORS = re.compile(
    r"(?:\bnot\b|\bno\b|\bnever\b|n't\b|\bwithout\b|\bdo not\b|\bnon\b|\bsin\b|\bpas\b|\bnicht\b|\bkein\w*|\bsem\b|\bnão\b|"
    r"\bne\b|아니|않|ない|不要|不)", re.I)
KEEP_CUES = re.compile(
    r"\b(?:keep|leave|still (?:need|want|use)|continue using|remain active|as it is|in place|only)\b", re.I)
SCOPE_LIMIT = re.compile(r"\b(?:marketing|promotional|newsletter|mailing|lists?|emails? (?:only|subscriptions?))\b", re.I)


def _negated(text: str, start: int) -> bool:
    window = text[max(0, start - 40): start]
    return bool(NEGATORS.search(window))


def is_deletion_request(text: str) -> bool:
    """True when the message asks for the account / personal data to be deleted."""
    sentences = re.split(r"(?<=[.!?。！？])\s+", text.strip())
    positive = False
    for sent in sentences:
        for m in DELETE_RE.finditer(sent):
            if _negated(sent, m.start()):
                continue
            if SCOPE_LIMIT.search(sent) and re.search(r"\bonly\b|\blists?\b", sent, re.I):
                continue  # e.g. "remove me from marketing lists only"
            if re.search(r"\bnot (?:a )?request", sent, re.I):
                continue
            positive = True
    if not positive:
        return False
    return True
