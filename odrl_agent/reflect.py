"""Semantic Checkpoint Extractor & RDF Graph Reflection Loop (AgentODRL Loop B).

Compares atomic semantic propositions extracted from the natural-language
source (``C_src``) against the actual compiled RDF graph (``C_rdf``) projected
back from ``compile_ir()``. Zero LLM calls in default deterministic mode;
catches dropped modalities, actions, constraints, and duties that syntactic
SHACL validation misses.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

import rdflib

from odrl_agent.ir import ACTIONS

_ODRL_NS = "http://www.w3.org/ns/odrl/2/"
_ODRL = rdflib.Namespace(_ODRL_NS)
_RDF = rdflib.RDF

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?;])\s+")
_GRANT_RE = re.compile(r"\b(can|may|allowed|permitted|permits|allow|grant)\b(?!\s+(?:not|never)\b)", re.IGNORECASE)
_DENIAL_RE = re.compile(
    r"\b(must not|may not|never|forbidden|prohibited|prohibits|cannot|no one may|nobody may|nothing may)\b",
    re.IGNORECASE,
)
_OBLIGATION_RE = re.compile(r"\b(must|shall|required to|obligated to)\b(?!\s+not\b)", re.IGNORECASE)
_NOBODY_RE = re.compile(r"\b(nobody|no one|nothing)\b", re.IGNORECASE)
_ISO_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_COUNT_RE = re.compile(r"\b(?:at most|up to|no more than|max(?:imum)?)\s+(\d+)\b", re.IGNORECASE)
_DURATION_DAYS_RE = re.compile(r"\bwithin\s+(\d+)\s+(days?|hours?|months?|years?)\b", re.IGNORECASE)

_ACTION_LEXICON: dict[str, str] = {
    **{a.casefold(): a for a in ACTIONS},
    "analyze": "derive",
    "analyse": "derive",
    "redistribute": "distribute",
    "copy": "reproduce",
    "view": "display",
    "erase": "delete",
    "credit": "attribute",
    "acknowledge": "attribute",
    "pay": "compensate",
}
_ACTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(rf"\b{re.escape(word)}\b", re.IGNORECASE), action)
    for word, action in sorted(_ACTION_LEXICON.items(), key=lambda kv: -len(kv[0]))
)

_MODALITY_PROPS = (
    ("permission", _ODRL.permission),
    ("prohibition", _ODRL.prohibition),
    ("obligation", _ODRL.obligation),
)


@dataclass(frozen=True)
class SemanticCheckpoint:
    kind: str  # "modality_action" | "constraint" | "duty"
    value: str
    clause: str = ""


@dataclass
class ReflectionReport:
    nl_checkpoints: list[dict[str, str]] = field(default_factory=list)
    rdf_checkpoints: list[dict[str, str]] = field(default_factory=list)
    omissions: list[str] = field(default_factory=list)
    coverage_recall: float = 1.0
    fidelity_f1: float = 1.0

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def extract_nl_checkpoints(source: str) -> list[SemanticCheckpoint]:
    """Deterministically extract atomic modality/action/bound checkpoints from NL."""
    text = source.strip()
    if not text:
        return []
    out: list[SemanticCheckpoint] = []
    seen: set[tuple[str, str]] = set()

    def add(kind: str, value: str, clause: str) -> None:
        key = (kind, value)
        if key not in seen:
            seen.add(key)
            out.append(SemanticCheckpoint(kind=kind, value=value, clause=clause[:160]))

    for sentence in _SENTENCE_SPLIT.split(text):
        sent = sentence.strip()
        if not sent:
            continue
        has_denial = bool(_DENIAL_RE.search(sent))
        # Handle mixed grant+denial sentences (e.g. "may read X, but may not distribute X")
        has_grant = bool(_GRANT_RE.search(sent)) and not _NOBODY_RE.search(sent)
        has_obl = bool(_OBLIGATION_RE.search(sent)) and not _NOBODY_RE.search(sent)

        # Split on contrast conjunctions inside a sentence to avoid cross-polluting modalities
        subclauses = re.split(r"\b(?:but|however|except|unless)\b|[,;]\s+(?=(?:must|may)\s+not\b)", sent, flags=re.IGNORECASE)
        for sub in subclauses:
            sub = sub.strip()
            if not sub:
                continue
            sub_denial = bool(_DENIAL_RE.search(sub))
            sub_grant = bool(_GRANT_RE.search(sub)) and not _NOBODY_RE.search(sub)
            sub_obl = bool(_OBLIGATION_RE.search(sub)) and not _NOBODY_RE.search(sub)
            if sub_denial:
                add("modality", "prohibition", sub)
            if sub_grant:
                add("modality", "permission", sub)
            if sub_obl and not sub_grant and not sub_denial:
                add("modality", "obligation", sub)

            matched_actions = [
                act for pat, act in _ACTION_PATTERNS if pat.search(sub)
            ]
            for act in matched_actions:
                if sub_denial and not sub_grant:
                    add("prohibited_action", act, sub)
                elif sub_grant:
                    add("permitted_action", act, sub)
                else:
                    add("action", act, sub)

        if not subclauses and (has_grant or has_denial or has_obl):
            if has_denial:
                add("modality", "prohibition", sent)
            if has_grant:
                add("modality", "permission", sent)

        for m in _ISO_DATE_RE.finditer(sent):
            add("date", m.group(1), sent)
        for m in _COUNT_RE.finditer(sent):
            add("count", m.group(1), sent)
        for m in _DURATION_DAYS_RE.finditer(sent):
            unit = m.group(2)[0].upper()
            prefix = "PT" if unit == "H" else "P"
            add("duration", f"{prefix}{m.group(1)}{unit}", sent)

    return out


def _local_name(node: Any) -> str:
    text = str(node)
    if text.startswith(_ODRL_NS):
        return text[len(_ODRL_NS):]
    if "#" in text:
        return text.rsplit("#", 1)[-1]
    if "/" in text:
        return text.rsplit("/", 1)[-1]
    return text


def _action_from_rdf(graph: rdflib.Graph, rule_node: Any) -> str | None:
    act = graph.value(rule_node, _ODRL.action)
    if act is None:
        return None
    if isinstance(act, rdflib.URIRef):
        return _local_name(act)
    val = graph.value(act, _RDF.value)
    return _local_name(val) if val is not None else _local_name(act)


def project_rdf_checkpoints(graph: rdflib.Graph) -> list[SemanticCheckpoint]:
    """Project compiled RDF graph back into atomic semantic checkpoints."""
    out: list[SemanticCheckpoint] = []
    seen: set[tuple[str, str]] = set()

    def add(kind: str, value: str) -> None:
        key = (kind, value)
        if key not in seen:
            seen.add(key)
            out.append(SemanticCheckpoint(kind=kind, value=value))

    def walk_constraints(node: Any) -> None:
        ro = graph.value(node, _ODRL.rightOperand)
        if ro is not None:
            val = str(ro)
            if _ISO_DATE_RE.match(val):
                add("date", val[:10])
            elif re.match(r"^\d+$", val):
                add("count", val)
            elif re.match(r"^P", val):
                add("duration", val)
        for prop in (_ODRL["and"], _ODRL["or"], _ODRL.xone):
            for child in graph.objects(node, prop):
                walk_constraints(child)

    def walk_duties(rule_node: Any) -> None:
        for prop in (_ODRL.duty, _ODRL.remedy, _ODRL.consequence):
            for d in graph.objects(rule_node, prop):
                act = _action_from_rdf(graph, d)
                if act:
                    add("action", act)
                    add("duty_action", act)
                for c in graph.objects(d, _ODRL.constraint):
                    walk_constraints(c)
                walk_duties(d)

    for mod_name, prop in _MODALITY_PROPS:
        for rule_node in graph.objects(None, prop):
            add("modality", mod_name)
            act = _action_from_rdf(graph, rule_node)
            if act:
                add("action", act)
                if mod_name == "permission":
                    add("permitted_action", act)
                elif mod_name == "prohibition":
                    add("prohibited_action", act)
            for c in graph.objects(rule_node, _ODRL.constraint):
                walk_constraints(c)
            act_obj = graph.value(rule_node, _ODRL.action)
            if act_obj is not None and not isinstance(act_obj, rdflib.URIRef):
                for r in graph.objects(act_obj, _ODRL.refinement):
                    walk_constraints(r)
            walk_duties(rule_node)

    return out


def evaluate_fidelity(source: str, graph: rdflib.Graph) -> ReflectionReport:
    """Compare ``C_src`` against ``C_rdf`` and report omissions and Fidelity F1."""
    nl_cps = extract_nl_checkpoints(source)
    rdf_cps = project_rdf_checkpoints(graph)

    rdf_modalities = {cp.value for cp in rdf_cps if cp.kind == "modality"}
    rdf_actions = {cp.value for cp in rdf_cps if cp.kind == "action"}
    rdf_prohib_actions = {cp.value for cp in rdf_cps if cp.kind == "prohibited_action"}
    rdf_dates = {cp.value for cp in rdf_cps if cp.kind == "date"}
    rdf_counts = {cp.value for cp in rdf_cps if cp.kind == "count"}
    rdf_durations = {cp.value for cp in rdf_cps if cp.kind == "duration"}

    omissions: list[str] = []
    matched = 0
    comparable = [cp for cp in nl_cps if cp.kind in ("modality", "prohibited_action", "date", "count", "duration")]
    for cp in comparable:
        hit = False
        if cp.kind == "modality":
            hit = cp.value in rdf_modalities or (
                cp.value == "permission" and "obligation" in rdf_modalities
            )
            if not hit:
                omissions.append(
                    f"semantic omission: source states {cp.value} ({cp.clause!r}) missing from RDF graph"
                )
        elif cp.kind == "prohibited_action":
            hit = cp.value in rdf_prohib_actions
            if not hit:
                omissions.append(
                    f"semantic omission: prohibited action {cp.value!r} ({cp.clause!r}) missing from RDF graph"
                )
        elif cp.kind == "date":
            hit = cp.value in rdf_dates
            if not hit:
                omissions.append(f"semantic omission: date {cp.value!r} missing from RDF graph")
        elif cp.kind == "count":
            hit = cp.value in rdf_counts
            if not hit:
                omissions.append(f"semantic omission: count {cp.value!r} missing from RDF graph")
        elif cp.kind == "duration":
            hit = cp.value in rdf_durations
            if not hit:
                omissions.append(f"semantic omission: duration {cp.value!r} missing from RDF graph")
        if hit:
            matched += 1

    # Also check permitted actions against all RDF actions (including duties/permissions)
    for cp in nl_cps:
        if cp.kind == "permitted_action":
            comparable.append(cp)
            if cp.value in rdf_actions:
                matched += 1
            else:
                omissions.append(
                    f"semantic omission: permitted action {cp.value!r} ({cp.clause!r}) missing from RDF graph"
                )

    total_src = len(comparable)
    recall = round(matched / total_src, 4) if total_src else 1.0
    rdf_core = len({(c.kind, c.value) for c in rdf_cps if c.kind in ("modality", "action", "date", "count", "duration")})
    precision = round(min(1.0, matched / rdf_core), 4) if rdf_core else (1.0 if total_src == 0 else 0.0)
    f1 = round(2 * precision * recall / (precision + recall), 4) if (precision + recall) > 0 else 0.0

    return ReflectionReport(
        nl_checkpoints=[{"kind": c.kind, "value": c.value, "clause": c.clause} for c in nl_cps],
        rdf_checkpoints=[{"kind": c.kind, "value": c.value, "clause": c.clause} for c in rdf_cps],
        omissions=omissions,
        coverage_recall=recall,
        fidelity_f1=f1,
    )
