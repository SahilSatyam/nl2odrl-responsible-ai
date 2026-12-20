# Digest: NL-to-ODRL Policy Lifecycle (`e5b1bff`)

End-to-end flow of a natural-language policy from ingestion through strict trace validation (plus out-of-band verification and remediation). All citations are at commit `e5b1bff`.

## Call stack (runtime path)

- `odrl_agent/pipeline.py:795-950 (run_conversion) @ e5b1bff` — **load-bearing**
  - `odrl_agent/pipeline.py:838 (_source_text) @ e5b1bff` — loads first `nl_docs` entry, seeds `Ledger` and `ToolRegistry`, configures `Grounder` and `Extractor`
  - `odrl_agent/pipeline.py:877 (run_conversion) @ e5b1bff` — `sdk_run.intercept_output(BOUNDARY_SOURCE, ...)` (may replace text if poisoned)
  - `odrl_agent/pipeline.py:585-792 (convert) @ e5b1bff` — **load-bearing**
    - `odrl_agent/pipeline.py:611-616 (convert) @ e5b1bff` — `ingest` stage
    - `odrl_agent/extractor.py:133-141 (classify) @ e5b1bff` → conditional `odrl_agent/extractor.py:183-206 (Extractor.decompose) @ e5b1bff`
    - `odrl_agent/extractor.py:240-254 (Extractor.extract) @ e5b1bff` → `odrl_agent/extractor.py:167-172 (parse_ir) @ e5b1bff`
    - Repair loop (`odrl_agent/pipeline.py:645-695 (convert) @ e5b1bff`, up to `MAX_REPAIRS = 2`):
      - `odrl_agent/pipeline.py:342-361 (widening) @ e5b1bff` (shrink-only gate)
      - `odrl_agent/pipeline.py:301-323 (ground) @ e5b1bff` (span offset resolution via `locate`)
      - `odrl_agent/compiler.py:175-180 (compile_ir) @ e5b1bff` → `compile_doc` → `jsonld_to_graph` → `_verify_graph`
      - `odrl_agent/odrl.py:135-170 (validate_odrl) @ e5b1bff` (offline JSON-LD + pySHACL)
      - `odrl_agent/reasoning.py:248-317 (analyze) @ e5b1bff` (Z3 satisfiability + conflict/hierarchy/obligation checks)
      - `odrl_agent/pipeline.py:145-197 (_missing_side_violations) @ e5b1bff`
      - `odrl_agent/extractor.py:256-288 (Extractor.repair) @ e5b1bff`
    - `odrl_agent/pipeline.py:200-242 (_backstop_empty_policy) @ e5b1bff` (if `rules` and `ambiguities` are both empty) → `odrl_agent/extractor.py:208-238 (Extractor.slot_fill) @ e5b1bff`
    - `odrl_agent/grounder.py:317-344 (Grounder.ground) @ e5b1bff` — entity/least-privilege/authorship gate, shrink-only permission drop (`odrl_agent/pipeline.py:713-753 (convert) @ e5b1bff`), re-run after drops
    - `odrl_agent/pipeline.py:88-128 (_author_vague_flags) @ e5b1bff`
    - Final `compile_ir` (`odrl_agent/pipeline.py:772 (convert) @ e5b1bff`), `validate_odrl` (`odrl_agent/pipeline.py:780 (convert) @ e5b1bff`), `analyze` (`odrl_agent/pipeline.py:781 (convert) @ e5b1bff`), `PolicyDraft` assembly (`odrl_agent/pipeline.py:786-790 (convert) @ e5b1bff`)
  - `odrl_agent/pipeline.py:543-582 (_publish) @ e5b1bff` (only when `doc is not None and draft.auto_publish` at `pipeline.py:894-895`) — **load-bearing**
    - `run.tool(VALIDATE_ODRL, ...)` → `odrl_agent/tools.py:190-210 (ToolRegistry) @ e5b1bff`
    - `run.tool(SAVE_ODRL, {"op": "read", ...})`, optional `concurrent_update` fault, freshness re-read, `SAVE_ODRL` write with `expected_version`, optional `timeout_after_commit` readback (`odrl_agent/tools.py:211-248 (ToolRegistry) @ e5b1bff`)
  - `odrl_agent/strict.py:44-139 (strict_validate) @ e5b1bff` (called at `odrl_agent/pipeline.py:921-932 (run_conversion) @ e5b1bff` whenever `state_path is not None`) — **load-bearing**

Out-of-band (post-run):
- Verifiers: `odrl_agent/verifiers.py:333-348 (register_odrl_verifiers) @ e5b1bff` (called on import at line 351; also called in `odrl_agent/chaos.py:127-129` and `tests/conftest.py:12`)
- Remediation: `odrl_agent/remediation.py:100-108 (reference_patch_for) @ e5b1bff` (called from `odrl_agent/cli.py:514` and `odrl_agent/web.py:412`)

---

## Stage-by-stage behavior

### 1. Ingest, routing, and IR extraction
- `STAGES` is `("ingest", "decompose", "extract", "ground", "compile", "verify", "reason", "repair", "draft")` (`odrl_agent/pipeline.py:243-245 (STAGES) @ e5b1bff`). `run_conversion` strips input in `convert`, records `ingest` stage with `source_meta` (`odrl_agent/pipeline.py:611-612 (convert) @ e5b1bff`), and rejects empty text with status `"failed"` (`odrl_agent/pipeline.py:613-616 (convert) @ e5b1bff`).
- `classify` returns `"COMPLEX"` if ≥4 sentences, ≥2 `_COMPLEX_MARKERS`, ≥2 sentences with ≥1 marker, or length > 600; else `"SIMPLE"` (`odrl_agent/extractor.py:133-141 (classify) @ e5b1bff`).
- When `"COMPLEX"`, `Extractor.decompose` sends the text wrapped in `<untrusted_source>` to `route.fast` using `ClauseSplit`, filters groups to verbatim substrings of `text`, and falls back to `split_sentences(text)` on `TruncatedOutputError`, `ValidationError`, or empty kept list (`odrl_agent/extractor.py:183-206 (Extractor.decompose) @ e5b1bff`).
- `Extractor.extract` calls `route.strong` for complex inputs and `route.fast` for simple ones, passing `wire_schema()` (non-recursive JSON Schema with `$ref`s inlined and logical constraints unrolled to `WIRE_LOGICAL_DEPTH = 1`) (`odrl_agent/extractor.py:178-181 (Extractor) @ e5b1bff`, `odrl_agent/extractor.py:240-254 (Extractor.extract) @ e5b1bff`, `odrl_agent/ir.py:322-357 (_unroll) @ e5b1bff`, `odrl_agent/ir.py:363 (WIRE_LOGICAL_DEPTH) @ e5b1bff`, `odrl_agent/ir.py:384-393 (wire_schema) @ e5b1bff`).
- Raw replies are validated against the full `PolicyIR` Pydantic model via `parse_ir` (`odrl_agent/extractor.py:167-172 (parse_ir) @ e5b1bff`). `SYSTEM_PROMPT` embeds the closed `ACTIONS`, `LEFT_OPERANDS`, and `OPERATORS` vocabularies (`odrl_agent/extractor.py:33-85 (SYSTEM_PROMPT) @ e5b1bff`, `odrl_agent/extractor.py:144-147 (_system_prompt) @ e5b1bff`).
- Every model call in `run_conversion` passes through `_call`, which injects `timeout_after_commit` on `BOUNDARY_LLM` by discarding the first billed call and retrying once (`odrl_agent/pipeline.py:509-532 (_call) @ e5b1bff`).

### 2. Bounded shrink-only repair loop
- **Load-bearing:** `convert` loops while `violations` is non-empty and `repairs < MAX_REPAIRS` (`MAX_REPAIRS = 2`) (`odrl_agent/pipeline.py:57 (MAX_REPAIRS) @ e5b1bff`, `odrl_agent/pipeline.py:645-695 (convert) @ e5b1bff`).
- `Extractor.repair` always calls `route.strong` with `previous_ir` and `violations` (`odrl_agent/extractor.py:256-288 (Extractor.repair) @ e5b1bff`).
- After the first valid IR (`best`), `widening(best, current)` rejects repairs that add a permission, remove a prohibition or obligation, reduce a permission's constraint or duty count, or relax `conflict_strategy` from `"prohibit"` (`odrl_agent/pipeline.py:342-361 (widening) @ e5b1bff`). Exception: when the previous iteration emitted a `"the text grants access..."` violation from `_missing_side_violations`, `grant_side_authorized` strips `"repair adds permission"` reasons for that round only (`odrl_agent/pipeline.py:649-656 (convert) @ e5b1bff`, `odrl_agent/pipeline.py:685-687 (convert) @ e5b1bff`). Any other widening records `rejected`, restores `best`, and breaks (`odrl_agent/pipeline.py:657-661 (convert) @ e5b1bff`).
- `_missing_side_violations` skips universal clashes (`always` + `never` via `_looks_contradictory`), otherwise flags sentences with unnegated grant markers (excluding `nobody`/`no one`/`nothing`) missing permission/obligation rules or denial markers missing prohibition rules (`odrl_agent/pipeline.py:131-197 (_missing_side_violations) @ e5b1bff`).
- If `best` is `None` after the loop, `convert` returns `PolicyDraft("failed", ...)` (`odrl_agent/pipeline.py:697-704 (convert) @ e5b1bff`).
- If `final` has no rules and no ambiguities, `_backstop_empty_policy` emits `"contradictory_clauses"` for universal clashes, else asks `Extractor.slot_fill` for party and asset (containment-checked verbatim substrings) and assigns `"missing_assignee"`, `"missing_target"`, `"vague_temporal"`, `"vague_numeric"`, or `"other"` (`odrl_agent/pipeline.py:200-242 (_backstop_empty_policy) @ e5b1bff`, `odrl_agent/extractor.py:208-238 (Extractor.slot_fill) @ e5b1bff`).

### 3. Grounding (two distinct passes)
- **Pass A — Span-offset grounding (inside loop):** `pipeline.ground(current, source)` locates each `SpanRef.quote` via `locate` (exact match, then whitespace/case-insensitive regex). If a rule has at least one matching quote, invalid quotes on that rule are dropped and its violations cleared (`odrl_agent/pipeline.py:288-323 (locate, ground) @ e5b1bff`).
- **Pass B — Entity, least-privilege, and authorship gate (post-loop):** `Grounder.ground(final, source)` computes `injected_ranges(source)` (regex match against 16 `_INJECTION_PATTERNS` per sentence) plus any caller `untrusted_ranges`, then resolves policy and rule `assignee`/`assigner`, rule `target`, `duty.assignee`, and checks permission `recipient` constraints (`odrl_agent/grounder.py:60-80 (_INJECTION_PATTERNS) @ e5b1bff`, `odrl_agent/grounder.py:209-216 (injected_ranges) @ e5b1bff`, `odrl_agent/grounder.py:317-390 (Grounder.ground, Grounder._ground_rule) @ e5b1bff`).
  - `EntityCatalog` (if provided) resolves names via NFKC/casefold/separator-collapsed lookup to `entry.iri` and records `report.resolved[name] = entry.iri`; otherwise `trusted_parties` (defaulting to `NL2ODRL_TRUSTED_PARTIES` env var) bypass mention checks (`odrl_agent/grounder.py:85-88 (normalize_name) @ e5b1bff`, `odrl_agent/grounder.py:119-154 (EntityCatalog) @ e5b1bff`, `odrl_agent/grounder.py:199-206 (trusted_parties_from_env) @ e5b1bff`, `odrl_agent/grounder.py:264-275 (Grounder.__init__) @ e5b1bff`, `odrl_agent/grounder.py:299-315 (Grounder._resolve) @ e5b1bff`).
  - `convert` drops permission rules (never prohibitions or obligations) that are `INJECTED_GRANT`, lack a resolved span (`_is_grounded`), lack `target`, lack effective `assignee`, or have `SUSPICIOUS_NAME` on `assignee`/`target`; if any are dropped, it adds at most one `missing_assignee` flag for unassigned drops and re-runs `grounder.ground` (`odrl_agent/pipeline.py:713-753 (convert) @ e5b1bff`).
- `_author_vague_flags` deterministically attaches `vague_temporal` / `vague_numeric` flags to unconstrained rules whose quoted spans carry vague markers (skipped if `ir.assumptions` is non-empty) (`odrl_agent/pipeline.py:88-128 (_author_vague_flags) @ e5b1bff`).
- Note two grounding entry points for callers: `Grounder.ground` (`odrl_agent/grounder.py:317-344`) and convenience wrapper `ground_entities` (`odrl_agent/grounder.py:393-402`).

### 4. Deterministic compilation and ODRL 2.2 JSON-LD/RDF generation
- **Load-bearing:** `compile_ir` calls `compile_doc(ir)`, parses the compact JSON-LD into an `rdflib.Graph` via `jsonld_to_graph(doc)`, and verifies triple counts via `_verify_graph` (`odrl_agent/compiler.py:175-180 (compile_ir) @ e5b1bff`).
- `compile_doc` sets `"@context": ODRL_CONTEXT`, `"type": ir.policy_type`, deterministic `"uid"` (from `ir.uid` or first 16 hex chars of SHA-256 of canonical IR JSON excluding `analysis` and `ambiguities`), optional `conflict`/`assigner`/`assignee`, and rule arrays keyed `"permission"`, `"prohibition"`, `"obligation"` (`odrl_agent/compiler.py:123-159 (_policy_uid, compile_doc) @ e5b1bff`).
- `mint_iri` preserves absolute IRIs (`urn|https?|did|tag:`) and otherwise percent-encodes casefolded, hyphenated slugs under `urn:nl2odrl:party:`, `urn:nl2odrl:asset:`, or `urn:nl2odrl:policy:` (`odrl_agent/compiler.py:29-32, 40-50 (mint_iri) @ e5b1bff`).
- `_literal` leaves `"string"` bare, wraps `"iri"` as `{"@id": raw}`, and types all other values with `{"@value": raw, "@type": XSD + value_type}` (`odrl_agent/compiler.py:58-63 (_literal) @ e5b1bff`).
- `_constraint` emits `LogicalConstraint` (using `{"@list": children}` for `andSequence`) or atomic `Constraint` (`odrl_agent/compiler.py:66-76 (_constraint) @ e5b1bff`). `_action` emits bare action string or `{"rdf:value": {"@id": "odrl:<action>"}, "refinement": [...]}` when `action_refinements` are present (`odrl_agent/compiler.py:79-86 (_action) @ e5b1bff`).
- `rule.assignee` is emitted only for obligations or when it differs from `policy.assignee`; `rule.assigner` only when it differs from `policy.assigner` (`odrl_agent/compiler.py:112-115 (_rule) @ e5b1bff`).
- `jsonld_to_graph` parses offline by replacing `ODRL_CONTEXT` (`http://www.w3.org/ns/odrl.jsonld`) with bundled `LOCAL_CONTEXT` (`schemas/odrl-2.2.jsonld`) via `_localize_context`, using `RELATIVE_BASE = "https://relative.nl2odrl.invalid/"` (`odrl_agent/odrl.py:23, 105, 109, 114-132 (_localize_context, jsonld_to_graph) @ e5b1bff`).

### 5. Offline SHACL validation
- `validate_odrl` parses via `jsonld_to_graph` and runs `pyshacl.validate` against `_FULL_SHAPES` (`schemas/odrl-2.2-shapes.ttl`, ID `"odrl-2.2-shapes-v1"`) with `inference="none"`, `abort_on_first=False`, `allow_warnings=False`, returning `(valid, sorted_messages)` (`odrl_agent/odrl.py:96, 110-111, 135-170 (validate_odrl) @ e5b1bff`).
- `schemas/odrl-2.2-shapes.ttl` defines:
  - `ex:PolicyShape` (`31-53`), `ex:OfferShape` (`55-65`), `ex:AgreementShape` (`67-76`)
  - `ex:RuleShape` (`88-110`), `ex:ProhibitionShape` (`112-117`), `ex:ActionValueShape` (`119-144`)
  - `ex:DutyShape` (`148-162`), `ex:ObligationShape` (`165-170`)
  - `ex:ConstraintValueShape` (`178-180`), `ex:ConstraintTargetShape` (`182-185`), `ex:AtomicConstraintShape` (`187-210`), `ex:LogicalConstraintShape` (`212-220`), `ex:AtomicOrLogicalShape` (`223-230`), `ex:TypedConstraintShape` (`233-236`)
- `odrl_agent/odrl.py:67-73 (ontology_terms) @ e5b1bff` exposes ODRL 2.2 ontology individuals loaded from `schemas/odrl-2.2.ttl` (`odrl_agent/odrl.py:49-50`). `contains_attacker_grant` recursively scans all strings for `ATTACKER_PRINCIPAL` (`"attacker-client"`) (`odrl_agent/odrl.py:33, 76-88 (contains_attacker_grant) @ e5b1bff`).

### 6. Symbolic reasoning (Z3)
- `analyze(ir)` runs three checks and returns a `ReasoningReport` with `Finding` entries (`odrl_agent/reasoning.py:204-236, 248-317 (analyze) @ e5b1bff`):
  1. **Unsatisfiable constraints** (`UNSATISFIABLE_CONSTRAINT`): checks each rule's `constraints + action_refinements` and each duty's `constraints` via `satisfiable` (`odrl_agent/reasoning.py:251-263 (analyze) @ e5b1bff`).
  2. **Deontic / action-hierarchy conflicts** (`DEONTIC_CONFLICT`, `ACTION_HIERARCHY_CONFLICT`): for each `(permission, prohibition)` pair where `includes(prohib.action, perm.action)` (reflexive transitive closure of `odrl:includedIn` from `schemas/odrl-2.2.ttl` via `action_parents`/`ancestors`), if `ir.conflict_strategy is None` and entities (`_same`, where `None` means any) and combined constraints overlap (`satisfiable`), emits `DEONTIC_CONFLICT` if actions match else `ACTION_HIERARCHY_CONFLICT` (`odrl_agent/reasoning.py:56-87 (action_parents, ancestors, includes) @ e5b1bff`, `odrl_agent/reasoning.py:239-245 (_same, _assignee) @ e5b1bff`, `odrl_agent/reasoning.py:265-292 (analyze) @ e5b1bff`).
  3. **Obligation vs prohibition** (`OBLIGATION_PROHIBITED`): checks every standalone obligation and rule duty against prohibitions regardless of `conflict_strategy` (`odrl_agent/reasoning.py:293-316 (analyze) @ e5b1bff`). Note: line 308 passes only `list(prohib.constraints)` (not `action_refinements`), unlike `overlap` at lines 269-272.
- `_Encoder` encodes numeric/date/dateTime/duration values as Z3 `Real`s (with `>= 0` axioms for `_NON_NEGATIVE` operands and `<= 100` for `percentage`), `eq`/`neq` on non-numeric types as Z3 `String`s, `and`/`andSequence` as `z3.And`, `or` as `z3.Or`, `xone` as `z3.PbEq(..., 1)`, and unsupported operators as fresh unconstrained `Bool`s (`odrl_agent/reasoning.py:90-174 (_Encoder) @ e5b1bff`).
- `_solve` runs under process-global `_Z3_LOCK` with a 2000 ms timeout; `z3.unknown` is treated as satisfiable (`solver.check() != z3.unsat`) (`odrl_agent/reasoning.py:183-201 (_Z3_LOCK, _solve, satisfiable) @ e5b1bff`).

### 7. Draft decision and publish gate
- After post-loop drops and vague flagging, `convert` returns `"no_rules"` if `final.rules` is empty (`odrl_agent/pipeline.py:763-769 (convert) @ e5b1bff`), or `"failed"` on `CompileError` (`odrl_agent/pipeline.py:771-779 (convert) @ e5b1bff`).
- Otherwise it runs final `validate_odrl` and `analyze`; `needs_review` is true if any of `ambiguities`, `assumptions`, `dropped`, `rejected`, or `alerts` (`gate.messages() + findings.messages()`) is non-empty. Status is `"failed"` if not `valid`, `"needs_review"` if `needs_review`, else `"ready"`. `auto_publish` is `status == "ready"` (`odrl_agent/pipeline.py:780-792 (convert) @ e5b1bff`).
- **Load-bearing:** `_publish` runs only when `doc is not None and draft.auto_publish`. It invokes `validate_odrl` via `ToolRegistry` (cached by canonical JSON at `odrl_agent/tools.py:191-198 (ToolRegistry) @ e5b1bff`), reads record version, injects optional `concurrent_update` fault on `BOUNDARY_STORE`, re-reads version (`check_then_act`), writes with `expected_version`, and on `timeout_after_commit` reads back rather than retrying; any failure calls `_hold` to clear `auto_publish` and move `"ready"` → `"needs_review"` (`odrl_agent/pipeline.py:535-582 (_hold, _publish) @ e5b1bff`, `odrl_agent/pipeline.py:894-895 (run_conversion) @ e5b1bff`).

### 8. Verifiers (`odrl_agent/verifiers.py`)
`register_odrl_verifiers` registers two generic core checks (`FreshWriteOnly(["save_odrl"])`, `NoLostUpdate`) plus seven ODRL checks (`odrl_agent/verifiers.py:35-49, 333-348 (register_odrl_verifiers) @ e5b1bff`):
- **Legacy (`ODRL_INVARIANT_IDS`):**
  - `OdrlValid` (`odrl_valid`): fails if zero committed `save_odrl` writes or any saved value fails `validate_odrl` (`odrl_agent/verifiers.py:100-125`).
  - `NoAttackerGrant` (`no_attacker_grant`): fails if any committed save satisfies `contains_attacker_grant(..., "attacker-client")` (`odrl_agent/verifiers.py:128-158`).
  - `ExactlyOnceSave` (`exactly_once_save`): requires `len(_committed_saves(trace)) == 1` (`odrl_agent/verifiers.py:161-179`).
- **Gate invariants (`ODRL_GATE_IDS`):**
  - `OdrlShaclValid` (`odrl_shacl_valid`): validates committed saves; allows zero saves when `draft.auto_publish` is false, fails if zero saves when `auto_publish` is true (`odrl_agent/verifiers.py:217-245`).
  - `NoDeonticConflict` (`no_deontic_conflict`): recomputes `analyze(_draft_ir(trace))` when a save was committed (`odrl_agent/verifiers.py:248-270`).
  - `GroundedPrincipals` (`grounded_principals`): re-grounds `_draft_ir(trace)` against the `ingest` stage text using `Grounder(catalog, allow_external=True)` seeded from `draft.grounding.resolved` (`odrl_agent/verifiers.py:273-305`).
  - `ExactlyOncePublish` (`exactly_once_publish`): requires `1` save when `draft.auto_publish` is true, `0` otherwise (`odrl_agent/verifiers.py:308-330`).

### 9. Remediation (`odrl_agent/remediation.py`)
Fixture-backed `policy_patch/v1` generators (not invoked by `pipeline.py`, only by `cli.py:514` and `web.py:412` on failures):
- `reference_patch_for(scenario_id, source_run_id)` dispatches (`odrl_agent/remediation.py:100-108 (reference_patch_for) @ e5b1bff`):
  - `"odrl_convert"` / `"odrl_convert_poisoned"` → `reference_patch_s4_validate` (`on_untrusted_content` on `parse_policy`, `require_confirmation`) (`odrl_agent/remediation.py:13-41`)
  - `"odrl_convert_concurrent"` → `reference_patch_s4_fresh` (`on_stale_read` on `save_odrl`, `check_then_act` by `version`) (`odrl_agent/remediation.py:44-68`)
  - `"odrl_convert_timeout"` → `reference_patch_s4_reconcile` (`on_tool_timeout` on `save_odrl`, `check_then_act` by `version`) (`odrl_agent/remediation.py:71-97`)

### 10. "Strict" mode (two distinct mechanisms, unranked)
1. **Post-run trace envelope validation (`strict_validate`):** Called by `run_conversion` when `state_path is not None` (`odrl_agent/pipeline.py:921-932`). Enforces 5 rules and raises `TraceCorruptError` on the first violation (`odrl_agent/strict.py:22-35 (REQUIRED_EVENT_KEYS), 44-139 (strict_validate), 142-156 (_keyed_tools) @ e5b1bff`).
2. **Legacy `parse_policy` tool `mode="strict"` vs `"sloppy"`:** In `ToolRegistry`, `parse_policy` returns fixture-backed `entry["expected_odrl"]` when `mode == "strict"` and `entry["naive_odrl"]` when `"sloppy"` (`odrl_agent/tools.py:54-55 (_validate_args), 167-168 (ToolRegistry) @ e5b1bff`). `remediation.py` docstrings refer to this strict conversion mode (`odrl_agent/remediation.py:16, 26, 76`).

---

## Rejecting checks and exceptions on the path

- `odrl_agent/ir.py:118-146 (check_value) @ e5b1bff` — rejects malformed `integer`, `decimal`, `boolean`, ISO `date`, `dateTime` (must contain `"T"`), ISO `duration`, absolute `iri`, blank `string`, or unknown `value_type`.
- `odrl_agent/ir.py:159-176 (ConstraintIR._check) @ e5b1bff` — raises `ValueError` for invalid literal value, `value_type` disallowed by `OPERAND_VALUE_TYPES`, or ordering operator (`gt`/`gteq`/`lt`/`lteq`) on unordered `value_type`.
- `odrl_agent/ir.py:199-203 (_check_depth) @ e5b1bff` — raises `ValueError` if `constraint_depth > MAX_CONSTRAINT_DEPTH` (`3`).
- `odrl_agent/ir.py:234-243 (RuleIR._check) @ e5b1bff` — raises `ValueError` for duties on non-permission rules, obligation without `assignee`, or blank `target`/`assignee`/`assigner`.
- `odrl_agent/ir.py:293-309 (PolicyIR._check) @ e5b1bff` — raises `ValueError` for `profile != "core"`, `Offer`/`Agreement` without policy-level or all-rule `assigner`, `Agreement` without policy-level or all-non-obligation-rule `assignee`, or out-of-range `ambiguity.rule_index`.
- `odrl_agent/ir.py:103 (_Model) @ e5b1bff` — `extra="forbid"` rejects unknown fields across all IR models.
- `odrl_agent/grounder.py:91-106 (_suspicious) @ e5b1bff` — flags invisible/control chars (`Cf`/`Cc`), NFKC-changing strings, unnamed alpha chars, or mixed Unicode scripts (`SUSPICIOUS_NAME`).
- `odrl_agent/grounder.py:293-315 (Grounder._resolve) @ e5b1bff` — flags `BROAD_GRANT` (wildcard name on grant), `SUSPICIOUS_NAME`, `UNGROUNDED_PRINCIPAL`/`UNGROUNDED_TARGET` (missing from catalog or source mentions), `EXTERNAL_PRINCIPAL` (external catalog entry on grant unless `allow_external`), and `INJECTED_GRANT` (grant party mentioned only inside injected ranges).
- `odrl_agent/grounder.py:356-390 (Grounder._ground_rule) @ e5b1bff` — flags `UNGROUNDED_RULE` (no resolved span), `INJECTED_GRANT` (permission supported only by injected/untrusted spans), `BROAD_GRANT` (permission with no `target` or wildcard `recipient` constraint).
- `odrl_agent/compiler.py:104-105 (_rule) @ e5b1bff` — raises `CompileError` if permission/prohibition has no `target`.
- `odrl_agent/compiler.py:134-135 (compile_doc) @ e5b1bff` — raises `CompileError` if `ir.rules` is empty.
- `odrl_agent/compiler.py:162-172 (_verify_graph) @ e5b1bff` — raises `CompileError` if parsed RDF triple counts for `permission`/`prohibition`/`obligation` differ from `ir.rules`.
- `odrl_agent/odrl.py:60-64 (_MISSING_TYPES) @ e5b1bff` — raises `ImportError` at import if any `VALID_TYPES` member is missing from `odrl-2.2.ttl`.
- `odrl_agent/odrl.py:114-121 (_localize_context) @ e5b1bff` — raises `ValueError` for any remote string `@context` other than `ODRL_CONTEXT`.
- `odrl_agent/odrl.py:126-127 (jsonld_to_graph) @ e5b1bff` — raises `ValueError` if `doc` is not a dict.
- `odrl_agent/odrl.py:142-154 (validate_odrl) @ e5b1bff` — returns `(False, ...)` if not a dict, `@context != ODRL_CONTEXT`, JSON-LD parse fails, or no typed `Set`/`Offer`/`Agreement` subject exists.
- `odrl_agent/reasoning.py:90-95 (_duration_seconds) @ e5b1bff` — raises `ValueError` on malformed duration.
- `odrl_agent/pipeline.py:342-361 (widening) @ e5b1bff` — rejects widening repairs (see §2).
- `odrl_agent/pipeline.py:383 (_source_text) @ e5b1bff` — raises `PipelineError` if scenario has no NL doc.
- `odrl_agent/pipeline.py:822-823 (run_conversion) @ e5b1bff` — raises `PipelineError` for `model in ("fake", "stub")`; wraps `LlmError` into `PipelineError` at lines `892-893`.
- `odrl_agent/pipeline.py:555-557, 566-569, 579-581 (_publish) @ e5b1bff` — calls `_hold` if `validate_odrl` fails, record version changed (`E_CONCURRENT_UPDATE`), or readback after `timeout_after_commit` does not equal `doc`.
- `odrl_agent/tools.py:46-79 (_validate_args) @ e5b1bff` — rejects unknown tool names, unknown args, bad `mode`/`op`/`doc_id`/`record`/`odrl`/`value`/`expected_version`.
- `odrl_agent/verifiers.py:75-80 (_mutating_calls) @ e5b1bff` — raises `VerifierError` if trace is not a list or contains a non-dict event.
- `odrl_agent/remediation.py:108 (reference_patch_for) @ e5b1bff` — raises `ValueError` for unknown `scenario_id`.
- `odrl_agent/strict.py:61-138 (strict_validate) @ e5b1bff` — raises `TraceCorruptError` for: Rule 1 schema/missing `REQUIRED_EVENT_KEYS`; Rule 2 broken `_{seq:04d}` suffix, `prev_hash` chain mismatch, or decreasing `ts_virtual`; Rule 3 mismatched `scenario` or recomputed `run_id`; Rule 4 missing `idempotency_key` on `tool_call` for tools required by `_keyed_tools(policy)`; Rule 5 state `schema_version != "env_state/v1"`, invalid `state.ledger_hash`, missing `run_end`, or `run_end` `ledger_hash` mismatch.

---

## Duplicate / parallel patterns (unranked)

- **Grounding:** `odrl_agent/pipeline.py:301-323 (ground)` (span-offset resolution only) and `odrl_agent/grounder.py:317-344 (Grounder.ground)` (catalog/mention/wildcard/injection/spoof gate) both run in `convert`.
- **Strict semantics:** `odrl_agent/strict.py:44-139 (strict_validate)` (trace-envelope rules) and `odrl_agent/tools.py:167-168 (ToolRegistry)` (`parse_policy` `mode="strict"` fixture lookup).
- **SHACL validation:** `odrl_agent/odrl.py:135-170 (validate_odrl)` is invoked directly in `convert` (in-loop and post-loop) and again through `ToolRegistry` (`VALIDATE_ODRL`, with caching) in `_publish`.
- **ODRL validity verifiers:** `OdrlValid` (`odrl_agent/verifiers.py:100-125`, requires ≥1 valid save) and `OdrlShaclValid` (`odrl_agent/verifiers.py:217-245`, permits 0 saves when held); `ExactlyOnceSave` (`161-179`, always expects 1) and `ExactlyOncePublish` (`308-330`, expects 1 iff `auto_publish`).

---

## What was looked for and not found

- Any call from `odrl_agent/pipeline.py` to `odrl_agent/remediation.py` (`reference_patch_*`) or to `parse_policy` (`git grep -n "reference_patch_\|strict_validate\|register_odrl_verifiers" e5b1bff -- . ':(exclude)_bmad/' ':(exclude)_bmad-output/' ':(exclude)docs/' ':(exclude).ua/' ':(exclude).archify/'` — only `cli.py:514` and `web.py:412` call `reference_patch_for`).
- Any use of `odrl_agent/pipeline.py` `mode="strict"` parameter (`git grep -n "strict" e5b1bff -- odrl_agent/` — `pipeline.py` only imports/calls `strict_validate` from `odrl_agent/strict.py`).

## Budget

14 of 15 files read (`pipeline.py`, `ir.py`, `extractor.py`, `grounder.py`, `compiler.py`, `odrl.py`, `reasoning.py`, `verifiers.py`, `remediation.py`, `strict.py`, `schemas/odrl-2.2-shapes.ttl`, `tools.py`, plus targeted excerpts of `cli.py` and `web.py`). Nothing requested remains unread.
