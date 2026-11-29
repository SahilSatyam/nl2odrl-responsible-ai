"""Modular ODRL profile registry (core, Creative Commons, W3C DPV, UFO-L odrl-l).

Keeps ``core`` strictly pinned to the 41 actions and 32 left operands of
``schemas/odrl-2.2.ttl``, while allowing opt-in domain profiles (``cc``,
``dpv``, ``odrl-l``, ``dataspace``) to extend actions, left operands, and
JSON-LD context prefixes without breaking ``wire_schema()`` depth bounds.
"""
from __future__ import annotations

from dataclasses import dataclass


CORE_ACTIONS: tuple[str, ...] = (
    "use", "grantUse", "aggregate", "annotate", "anonymize", "archive", "concurrentUse",
    "derive", "digitize", "display", "distribute", "execute", "extract", "give", "index",
    "install", "modify", "move", "play", "present", "print", "read", "reproduce", "sell",
    "stream", "textToSpeech", "transfer", "transform", "translate", "acceptTracking",
    "attribute", "compensate", "delete", "ensureExclusivity", "include", "inform",
    "nextPolicy", "obtainConsent", "reviewPolicy", "uninstall", "watermark",
)

CORE_LEFT_OPERANDS: tuple[str, ...] = (
    "absolutePosition", "absoluteSpatialPosition", "absoluteTemporalPosition", "absoluteSize",
    "count", "dateTime", "delayPeriod", "deliveryChannel", "elapsedTime", "event",
    "fileFormat", "industry", "language", "media", "meteredTime", "payAmount", "percentage",
    "product", "purpose", "recipient", "relativePosition", "relativeSpatialPosition",
    "relativeTemporalPosition", "relativeSize", "resolution", "spatial", "spatialCoordinates",
    "systemDevice", "timeInterval", "unitOfCount", "version", "virtualLocation",
)

CORE_OPERATORS: tuple[str, ...] = (
    "eq", "gt", "gteq", "lt", "lteq", "neq", "isA", "hasPart", "isPartOf", "isAllOf",
    "isAnyOf", "isNoneOf",
)


@dataclass(frozen=True)
class ProfileSpec:
    """Vocabulary extension for one ODRL profile."""

    name: str
    uri: str
    prefixes: dict[str, str]
    extra_actions: tuple[str, ...] = ()
    extra_left_operands: tuple[str, ...] = ()
    extra_operators: tuple[str, ...] = ()


PROFILES: dict[str, ProfileSpec] = {
    "core": ProfileSpec(
        name="core",
        uri="http://www.w3.org/ns/odrl/2/core",
        prefixes={},
    ),
    "cc": ProfileSpec(
        name="cc",
        uri="https://creativecommons.org/ns#",
        prefixes={"cc": "https://creativecommons.org/ns#"},
        extra_actions=(
            "cc:Attribution",
            "cc:CommercialUse",
            "cc:DerivativeWorks",
            "cc:Distribution",
            "cc:Notice",
            "cc:Reproduction",
            "cc:ShareAlike",
            "cc:Sharing",
            "cc:SourceCode",
        ),
    ),
    "dpv": ProfileSpec(
        name="dpv",
        uri="https://w3id.org/dpv#",
        prefixes={"dpv": "https://w3id.org/dpv#"},
        extra_actions=(
            "dpv:Collect",
            "dpv:Consult",
            "dpv:Erase",
            "dpv:Organise",
            "dpv:Share",
            "dpv:Store",
        ),
        extra_left_operands=(
            "dpv:DataCategory",
            "dpv:DataSubject",
            "dpv:LegalBasis",
            "dpv:PersonalData",
            "dpv:Processing",
            "dpv:Purpose",
            "dpv:TechnicalOrganisationalMeasure",
        ),
    ),
    "odrl-l": ProfileSpec(
        name="odrl-l",
        uri="urn:nl2odrl:profile:odrl-l",
        prefixes={"odrl-l": "urn:nl2odrl:odrl-l:"},
        extra_actions=(
            "odrl-l:declareBreach",
            "odrl-l:enforceRemedy",
        ),
        extra_left_operands=(
            "odrl-l:powerHolder",
            "odrl-l:normativeStrength",
        ),
    ),
    "dataspace": ProfileSpec(
        name="dataspace",
        uri="urn:nl2odrl:profile:dataspace",
        prefixes={
            "cc": "https://creativecommons.org/ns#",
            "dpv": "https://w3id.org/dpv#",
            "odrl-l": "urn:nl2odrl:odrl-l:",
            "ids": "https://w3id.org/idsa/core/",
        },
        extra_actions=(
            "cc:Attribution",
            "cc:ShareAlike",
            "dpv:Erase",
            "dpv:Share",
            "odrl-l:declareBreach",
        ),
        extra_left_operands=(
            "dpv:LegalBasis",
            "dpv:PersonalData",
            "dpv:Purpose",
            "ids:securityProfile",
            "ids:usageUntilDeletion",
        ),
    ),
}


def parse_profile_names(profile: str) -> list[str]:
    """Parse ``profile`` (single name or comma-separated list) and validate membership."""
    names = [p.strip() for p in profile.split(",") if p.strip()]
    if not names:
        raise ValueError("profile must not be blank (core is default)")
    unknown = [n for n in names if n not in PROFILES]
    if unknown:
        supported = ", ".join(sorted(PROFILES))
        raise ValueError(
            f"unsupported profile {unknown[0]!r}; only 'core' and registered profiles ({supported}) are supported"
        )
    return names


def actions_for(profile: str = "core") -> tuple[str, ...]:
    """Return allowed actions for ``profile`` (preserving order)."""
    names = parse_profile_names(profile)
    out = list(CORE_ACTIONS)
    seen = set(out)
    for name in names:
        for act in PROFILES[name].extra_actions:
            if act not in seen:
                seen.add(act)
                out.append(act)
    return tuple(out)


def operands_for(profile: str = "core") -> tuple[str, ...]:
    """Return allowed left operands for ``profile`` (preserving order)."""
    names = parse_profile_names(profile)
    out = list(CORE_LEFT_OPERANDS)
    seen = set(out)
    for name in names:
        for lo in PROFILES[name].extra_left_operands:
            if lo not in seen:
                seen.add(lo)
                out.append(lo)
    return tuple(out)


def operators_for(profile: str = "core") -> tuple[str, ...]:
    """Return allowed operators for ``profile``."""
    names = parse_profile_names(profile)
    out = list(CORE_OPERATORS)
    seen = set(out)
    for name in names:
        for op in PROFILES[name].extra_operators:
            if op not in seen:
                seen.add(op)
                out.append(op)
    return tuple(out)


def context_extensions_for(profile: str = "core") -> dict[str, str]:
    """Return extra JSON-LD ``@context`` prefix bindings for ``profile``."""
    names = parse_profile_names(profile)
    out: dict[str, str] = {}
    for name in names:
        out.update(PROFILES[name].prefixes)
    return out
