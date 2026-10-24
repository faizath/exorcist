"""Per-case audit: link evidence to the subject, derive state, emit steps."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import states
from .activity import ActivityIndex, catalog_links
from .evidence.model import Obs
from .evidence.registry import LoadedFile, load_evidence
from .identity import IdentityResolver, Profile
from .intent import is_deletion_request
from .lattice import Lattice
from .loaders import Dataset, Request
from .steps import Item, build_steps, has_finding

FIX_KINDS_PRESENT = {"account", "search", "export", "marketing", "support_attachment", "object", "cache"}


@dataclass
class Context:
    ds: Dataset
    resolver: IdentityResolver
    files: dict[str, LoadedFile]
    links: dict
    act: ActivityIndex
    by_resource: dict[str, list[Obs]] = field(default_factory=lambda: defaultdict(list))
    file_time: dict[str, datetime] = field(default_factory=dict)
    lattice: Lattice | None = None

    @classmethod
    def build(cls, ds: Dataset) -> "Context":
        links = catalog_links(ds)
        files = load_evidence(ds, links)
        ctx = cls(ds=ds, resolver=IdentityResolver(ds), files=files, links=links, act=ActivityIndex.build(ds))
        ctx.lattice = Lattice(ds.activity)
        for fid, lf in files.items():
            ctx.file_time[fid] = lf.meta.captured_at
            for o in lf.obs:
                ctx.by_resource[o.resource_id].append(o)
        return ctx


def obs_time(ctx: Context, o: Obs) -> datetime:
    return o.observed_at or ctx.file_time[o.file_id]


def visible(ctx: Context, o: Obs, audit_at: datetime) -> bool:
    return ctx.file_time[o.file_id] <= audit_at and obs_time(ctx, o) <= audit_at


def merge_same_file(obs: list[Obs]) -> list[Obs]:
    """A resource seen in several tables of one file: presence in any copy counts."""
    return obs


def latest(ctx: Context, rid: str, audit_at: datetime) -> list[Obs]:
    """Observations of ``rid`` from the most recent visible (file, time)."""
    cands = [o for o in ctx.by_resource.get(rid, ()) if visible(ctx, o, audit_at)]
    if not cands:
        return []
    key = lambda o: (ctx.file_time[o.file_id], obs_time(ctx, o))
    best = max(key(o) for o in cands)
    return [o for o in cands if key(o) == best]


def summarize(group: list[Obs], audit_at) -> dict:
    kind = group[0].kind
    ex = any(states.exists(o) for o in group)
    d = {"kind": kind, "system": group[0].system_id, "exists": ex, "file": group[0].file_id}
    if kind in ("analytics", "support_message", "tombstone"):
        d["identifiable"] = any(states.identifiable(o) for o in group if states.exists(o))
    if kind == "connector":
        d["active"] = any(states.active_flow(o) for o in group)
    if kind == "backup":
        d["restorable"] = any(states.restorable(o) for o in group)
    if kind in ("audit", "legal"):
        d["retained"] = any(states.retained(o, audit_at) for o in group)
    return d


def find_carrier(ctx: Context, profile: Profile, audit_at: datetime):
    """Most recent evidence file (<= audit_at) that mentions the subject, with its linked resources."""
    toks = profile.tokens()
    best = None
    for fid, lf in ctx.files.items():
        if lf.meta.captured_at > audit_at:
            continue
        rids = {o.resource_id for o in lf.obs if obs_time(ctx, o) <= audit_at and (o.tokens() & toks)}
        if not rids:
            continue
        key = (lf.meta.captured_at, len(rids))
        if best is None or key > best[0]:
            best = (key, fid, rids)
    return (best[1], best[2]) if best else (None, set())



ORIGIN_KEYWORD = {
    "account_service": "account", "search_service": "search", "analytics_platform": "analytics",
    "support_platform": "support", "export_service": "export", "integration_service": "integration",
    "backup_service": "backup", "security_service": "security", "object_storage": "object",
}


@dataclass
class CaseState:
    req: Request
    profile: Profile
    carrier: str | None
    linked: set[str]
    carrier_rids: set[str]
    candidates: list = field(default_factory=list)     # (score, anchor, chain)
    anchor: object = None
    chain: list = field(default_factory=list)


def retention_records(ctx: Context, profile: Profile, audit_at: datetime) -> set[str]:
    """Audit/legal-hold records name their subject explicitly; accept any capture
    whose own event time is not after the audit."""
    toks = profile.tokens()
    out = set()
    for lf in ctx.files.values():
        for o in lf.obs:
            if o.kind in ("audit", "legal") and obs_time(ctx, o) <= audit_at and (o.tokens() & toks):
                out.add(o.resource_id)
    return out


def prepare(ctx: Context, req: Request) -> CaseState:
    profile = ctx.resolver.resolve(req)
    carrier, linked = find_carrier(ctx, profile, req.audit_at)
    linked = set(linked) | retention_records(ctx, profile, req.audit_at)
    carrier_rids = {o.resource_id for o in ctx.files[carrier].obs} if carrier else set()
    st = CaseState(req, profile, carrier, linked, carrier_rids)
    lat = ctx.lattice
    obs_by_rid: dict[str, list[Obs]] = defaultdict(list)
    if carrier:
        for o in ctx.files[carrier].obs:
            obs_by_rid[o.resource_id].append(o)
    ptoks = profile.tokens()

    def affinity(rid: str) -> int:
        """+ when the record names this subject, - when it names someone else."""
        score = 0
        for o in obs_by_rid.get(rid, ()):
            if o.tokens() & ptoks:
                return 6
            if o.emails or o.users or o.phones or o.hashes:
                score = -8
        return score

    linked_accounts = {r for r in linked if r.startswith("account_")}
    if linked_accounts:
        anchors = [a for r in linked_accounts for a in lat.anchor_by_account.get(r, [])]
    else:
        anchors = lat.anchors_near(req.reported_at, 130, 20)
    for an in anchors:
        acc_in = an.account_id in carrier_rids
        options = [c for chains in an.chains.values() for c in chains] or [[]]
        for chain in options:
            rids = {e.resource_id for e in chain}
            matched = len(rids & carrier_rids)
            score = (10 if acc_in else 0) + 3 * matched - 2 * (len(rids) - matched)
            score += sum(affinity(r) for r in rids | {an.account_id})
            if not chain:
                score -= 1
            st.candidates.append((score, an, chain))
    st.candidates.sort(key=lambda c: -c[0])
    return st


def assign_anchors(states: list[CaseState]) -> None:
    """Greedy one-to-one assignment of account anchors to cases."""
    taken: dict[int, int] = {}
    pending = [s for s in states if s.candidates]
    while pending:
        best = None
        for s in pending:
            avail = [c for c in s.candidates if id(c[1].event) not in taken]
            if not avail:
                continue
            top = avail[0]
            second = next((c[0] for c in avail[1:] if id(c[1].event) != id(top[1].event)), -99)
            margin = top[0] - second
            key = (margin, top[0])
            if best is None or key > best[0]:
                best = (key, s, top)
        if best is None:
            break
        _, s, top = best
        s.anchor, s.chain = top[1], top[2]
        taken[id(top[1].event)] = 1
        pending.remove(s)


def latest_any(ctx: Context, rid: str, audit_at: datetime) -> list[Obs]:
    cands = [o for o in ctx.by_resource.get(rid, ()) if obs_time(ctx, o) <= audit_at]
    if not cands:
        return []
    best = max(obs_time(ctx, o) for o in cands)
    return [o for o in cands if obs_time(ctx, o) == best]


def carrier_obs(ctx: Context, st: CaseState, rid: str) -> list[Obs]:
    audit_at = st.req.audit_at
    if rid.startswith(("audit_record_", "legal_hold_")):
        return latest_any(ctx, rid, audit_at)
    if st.carrier:
        grp = [o for o in ctx.files[st.carrier].obs if o.resource_id == rid and obs_time(ctx, o) <= audit_at]
        if grp:
            return grp
    return latest(ctx, rid, audit_at)


def fallback_file(ctx: Context, st: CaseState, system_id: str) -> str | None:
    """File of the latest capture whose origin names the system (negative evidence)."""
    if st.carrier and system_id == "account_service":
        return st.carrier
    kw = ORIGIN_KEYWORD.get(system_id, "")
    best = None
    for fid, lf in ctx.files.items():
        if lf.meta.captured_at <= st.req.audit_at and kw and kw in lf.meta.origin:
            if best is None or lf.meta.captured_at > ctx.file_time[best]:
                best = fid
    return best


def to_item(rid: str, grp: list[Obs], audit_at, ctx: Context | None = None) -> Item | None:
    s = summarize(grp, audit_at)
    k = s["kind"]
    if k == "support_message" and ctx is not None:
        # the deletion worker removes whole support records (attachments) and
        # redacts message bodies; its operation tells which one this is
        ops = {a.event_type for a in ctx.act.by_resource.get(rid, ())}
        if "DELETE_RECORD" in ops and "REDACT_RECORD" not in ops:
            k = s["kind"] = "support_attachment"
    if k in FIX_KINDS_PRESENT:
        if not s["exists"] and k != "account":
            return None
        return Item(s["system"], rid, k, s["exists"], s["file"])
    if k in ("analytics", "support_message", "tombstone"):
        if not s["exists"]:
            return None
        return Item(s["system"], rid, k, s["identifiable"], s["file"])
    if k == "connector":
        return Item(s["system"], rid, k, s["active"], s["file"])
    if k == "backup":
        return Item(s["system"], rid, k, s["restorable"], s["file"])
    if k in ("audit", "legal"):
        return Item(s["system"], rid, k, False, s["file"], retained=s["retained"])
    return None


def solve_state(ctx: Context, st: CaseState) -> tuple[str, list[dict]]:
    audit_at = st.req.audit_at
    rids = set(st.linked)
    if st.anchor is not None:
        rids.add(st.anchor.account_id)
        rids |= {e.resource_id for e in st.chain}
    items: dict[str, Item] = {}
    for rid in sorted(rids):
        grp = carrier_obs(ctx, st, rid)
        if not grp:
            if rid.startswith("account_"):
                fid = fallback_file(ctx, st, "account_service")
                if fid:
                    items[rid] = Item("account_service", rid, "account", False, fid)
            continue
        it = to_item(rid, grp, audit_at, ctx)
        if it and ctx.file_time[it.evidence_id] > audit_at:
            it.evidence_id = st.carrier or it.evidence_id
        if it:
            items[rid] = it
    steps = build_steps(list(items.values()))
    status = "INCOMPLETE" if has_finding(steps) else "COMPLETE"
    return status, steps


def not_a_deletion(ctx: Context, req: Request, st: CaseState | None = None) -> bool:
    """The wording asks for no deletion and nothing shows a deletion pipeline for the subject."""
    if is_deletion_request(req.request_text):
        return False
    if st is None:
        st = prepare(ctx, req)
    accounts = [r for r in st.linked if r.startswith("account_")]
    classified = any(a.event_type == "CLASSIFY_REQUEST" for r in accounts for a in ctx.act.by_resource.get(r, ()))
    if classified:
        return True
    # a carrier-confirmed anchor means the deletion pipeline really ran for this subject
    return not (st.candidates and st.candidates[0][0] >= 10)


def solve_all(ctx: Context, requests: list[Request]) -> dict[str, tuple[str, list[dict]]]:
    out: dict[str, tuple[str, list[dict]]] = {}
    sts = []
    for r in requests:
        st = prepare(ctx, r)
        if not_a_deletion(ctx, r, st):
            out[r.case_id] = ("NOT_APPLICABLE", [])
        else:
            sts.append(st)
    assign_anchors(sts)
    for s in sts:
        out[s.req.case_id] = solve_state(ctx, s)
    return {r.case_id: out[r.case_id] for r in requests}
