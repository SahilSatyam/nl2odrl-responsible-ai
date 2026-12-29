# From English to ODRL: a walkthrough of the NL → ODRL pipeline

This guide follows one complex policy sentence through the codebase, from the text a user types to the ODRL document that comes out. It assumes you have never heard of ODRL and have not read this repository.

- [1. What this project does](#1-what-this-project-does)
- [2. The big picture](#2-the-big-picture)
- [3. The running example](#3-the-running-example)
- [4. Stage-by-stage walkthrough](#4-stage-by-stage-walkthrough)
- [5. Final ODRL output](#5-final-odrl-output)
- [6. What the codebase does not support](#6-what-the-codebase-does-not-support)
- [7. Glossary](#7-glossary)

> **How the examples in this guide were produced.** No live model was called. The model replies are scripted stand-ins that a good model would plausibly return, because a real model's wording changes from run to run. Everything after the model call is the repository's real code, run through `odrl_agent.pipeline.convert`. Every "Output" block below is real program output. To reproduce it yourself:
>
> ```powershell
> $env:PYTHONPATH=".;tests"; python docs/examples/walkthrough_demo.py      # bash: PYTHONPATH=.:tests python ...
> ```
>
> The script is [`docs/examples/walkthrough_demo.py`](examples/walkthrough_demo.py). It needs no API key.

---

## 1. What this project does

**The problem.** Organizations write rules about data in plain language: "The university may read this dataset in Europe until the end of 2026." Computers cannot enforce a sentence. They need a precise, structured format.

**ODRL** (Open Digital Rights Language) is a W3C standard format for exactly that. An ODRL document says *who* may or must or must not do *what* to *which thing*, under *which conditions*. It is usually written as JSON-LD (a JSON dialect that gives every word a globally unique meaning, explained in the glossary).

**This project** converts the English sentence into an ODRL document. A language model (an LLM) reads the English, but it is treated as an untrusted helper. It never writes ODRL. It only fills in a small, strictly typed form. Ordinary deterministic code then does the rest: it checks the form, grounds fuzzy source quotes and concepts against finite knowledge bases, compiles the form to ODRL, validates the result against SHACL, checks consistency with Z3, evaluates semantic fidelity against the compiled RDF graph, instantiates UFO-L legal positions, and decides whether the result is safe to publish or needs a human to look at it. Deterministic companion modules can also carve overlapping prohibitions out of permissions, normalise rules (including $NS(P, V) \setminus NS(F, V)$ deontic elimination), compare two policies, and enforce a compiled policy (with obligations and triggered remedies) at runtime.

The reason for this design: an LLM that writes ODRL directly sometimes grants *more* access than the sentence said. In access control, granting too much is the failure that matters.

### The ODRL building blocks you will meet

| ODRL part | Plain meaning | Example in this guide |
|---|---|---|
| **Policy** (`Set`, `Offer`, `Agreement`) | The whole document. The type says how many parties are named and whether the policy is a proposal or a deal | `Agreement` |
| **Asset** (`target`) | The thing the rules are about | the 2026 Healthcare Analytics Dataset |
| **Party** (`assigner`, `assignee`) | Who grants the rules (assigner) and who receives them (assignee) | Acme Data Corp, University Research Labs |
| **Permission** | Something the assignee *may* do | read, derive (analyze) |
| **Action** | The verb inside a rule | `read`, `derive`, `distribute` |
| **Constraint** | A condition that limits when or where a rule applies | in the EU, until 2026-12-31 |
| **Duty** | Something the assignee *must* do in return for a permission | attribute, delete copies |
| **Prohibition** | Something the assignee *must not* do | distribute, use commercially |

---

## 2. The big picture

```mermaid
flowchart TD
    UI["Studio UI or API client<br/>POST /api/convert"] --> APP["app.py: convert()<br/>web.py: RunRegistry.start()"]
    APP --> RC["pipeline.py: run_conversion()<br/>opens trace + ledger"]
    RC --> CV["pipeline.py: convert()<br/>the stage loop"]

    CV --> S1["1 ingest<br/>trim text"]
    S1 --> S1B["1b rewrite (if needed)<br/>extractor.inline_references (multi-sentence/§ DAG)<br/>or Extractor.rewrite"]
    S1B --> S2["2 classify + decompose / split<br/>classify + classify_route (SIMPLE | PARALLEL | RECURSIVE)<br/>Extractor.decompose or split_semantic_units"]
    S2 --> S3["3 extract<br/>Extractor.extract / extract_parallel<br/>OSES prompts + wire_schema(profile)"]
    S3 --> S4["4 schema check<br/>ir.py: PolicyIR v1.3 + profiles.py"]
    S4 --> S5["5 ground spans + KB<br/>grounder.locate_span (fuzzy) + kb.ground_constraints"]
    S5 --> S6["6 compile<br/>compiler.py: compile_ir (JSON-LD + RDF)"]
    S6 --> S7["7 SHACL verify<br/>odrl.py: validate_odrl (_FULL_SHAPES / _PROFILE_SHAPES)"]
    S7 --> S8["8 reason with Z3 + KB<br/>reasoning.py: analyze (COMPLIANCE_ACTIONS + 3-valued)"]
    S8 -- "violations / omissions and repairs left" --> RP["9 repair<br/>Extractor.repair + path-aware SCR_RULES<br/>shrink-only (or reflection restore), at most 2"]
    RP --> S5
    S8 -- "clean, or repairs used up" --> GR["10 grounding gate + passes<br/>Grounder.ground + optional carve() / normalise()<br/>positions.report() + reflect.evaluate_fidelity()"]
    GR --> DR["11 draft + status<br/>PolicyDraft (positions, reflection, alerts)"]
    DR --> PG{"auto_publish?"}
    PG -- "yes: status ready" --> PUB["_publish()<br/>validate, read, re-read, write once"]
    PG -- "no: needs_review" --> REV["Review queue<br/>GET /api/drafts<br/>publish.py: decide(override_conflicts)"]
    REV -- "approve or edit" --> OUT
    PUB --> OUT["Published ODRL JSON-LD"]

    OUT -.-> ENF["enforce.py: enforce() / enforce_with_audit()<br/>runtime Usage Decisions + obligations + remedies"]
    DR -.-> POS["positions.py: report()<br/>UFO-L legal positions + Power authority"]
    DR -.-> CMP["compare.py: compare()<br/>asymmetric containment"]

    SH[("schemas/<br/>odrl-2.2.jsonld<br/>odrl-2.2-shapes.ttl<br/>odrl-2.2.ttl")] -.-> S6
    SH -.-> S7
    SH -.-> S8
    TR[("hash-chained trace<br/>JSONL")] -.- CV
```

Two rules shape the whole diagram:

1. **The model is called only inside `extractor.py`:** `rewrite` (only when implicit cross-references appear), `decompose` / `split_semantic_units` (only for complex/parallel text), `extract` / `extract_parallel`, and `repair` (plus a narrow `slot_fill` backstop if a non-empty text yields zero rules and zero ambiguities). Every other box is plain deterministic code, with no model and no network.
2. **Nothing is published unless every check is clean.** Any ambiguity, assumption, ungrounded entity, unknown constraint, open-world policy, reflection omission (when `enable_reflection_gate=True`), or conflict sends the draft to a human.

### Where the files live

| Concern | File |
|---|---|
| HTTP entry | `odrl_agent/app.py` (`POST /api/convert`, `POST /api/runs/{key}/publish`), `odrl_agent/web.py` (`RunRegistry`, `build_inline_run`) |
| Stage orchestration | `odrl_agent/pipeline.py` (`run_conversion`, `convert`, `PolicyDraft`) |
| Model prompts, routing, inlining, SCR | `odrl_agent/extractor.py` (`Extractor`, `classify_route`, `inline_references`, `split_semantic_units`, `extract_parallel`, `SCR_RULES`), `prompts/oses/*.md`, `odrl_agent/llm.py` (`StructuredLlm`) |
| The typed form & profiles | `odrl_agent/ir.py` (`PolicyIR`, `IR_VERSION = "1.3"`), `odrl_agent/profiles.py` (`PROFILES`, `actions_for`, `operands_for`) |
| Entity, fuzzy span & least-privilege checks | `odrl_agent/grounder.py` (`Grounder`, `locate_span`, `canonical_with_offsets`) |
| Offline knowledge bases | `odrl_agent/kb.py` (`SPATIAL_KB`, `PURPOSE_KB`, `LANGUAGE_KB`, `ground_constraints`) |
| IR to ODRL | `odrl_agent/compiler.py` (`compile_ir`, `compile_doc`) |
| Validation | `odrl_agent/odrl.py` (`validate_odrl`, `_FULL_SHAPES`, `_PROFILE_SHAPES`) |
| Logic & KB checks | `odrl_agent/reasoning.py` (`analyze`, `check_satisfiable`, `COMPLIANCE_ACTIONS`) |
| Semantic reflection loop | `odrl_agent/reflect.py` (`extract_nl_checkpoints`, `project_rdf_checkpoints`, `evaluate_fidelity`) |
| Permission carving & normal form | `odrl_agent/carve.py` (`carve`), `odrl_agent/normalise.py` (`normalise`, `normalise_canonical`) |
| Legal positions, compare, enforce | `odrl_agent/positions.py` (`report`), `odrl_agent/compare.py` (`compare`), `odrl_agent/enforce.py` (`enforce`, `enforce_with_audit`) |
| Human review & trace gates | `odrl_agent/publish.py` (`decide`, `review_draft`, `FATAL_FINDING_CODES`, `OVERRIDABLE_CONFLICT_CODES`), `odrl_agent/verifiers.py` (`ODRL_GATE_IDS`) |
| ODRL vocabulary and rules | `schemas/odrl-2.2.jsonld`, `schemas/odrl-2.2-shapes.ttl`, `schemas/odrl-2.2.ttl` |

---

## 3. The running example

This is the input, character for character (362 characters, two sentences):

> *Acme Data Corp permits University Research Labs to read and analyze the 2026 Healthcare Analytics Dataset strictly within the European Union until December 31, 2026, provided they attribute Acme Data Corp in any published results and delete all local copies after expiration. Redistributing the dataset or using it for commercial purposes is strictly prohibited.*

Here is how its phrases map to ODRL parts, before any code touches them:

| Phrase | ODRL part |
|---|---|
| "Acme Data Corp permits … " | Policy type, `assigner` |
| "University Research Labs" | `assignee` |
| "the 2026 Healthcare Analytics Dataset" | `target` (asset) |
| "read and analyze" | two permissions (`read`, plus an action for "analyze") |
| "within the European Union" | spatial constraint |
| "until December 31, 2026" | temporal constraint |
| "attribute Acme Data Corp … and delete all local copies after expiration" | two duties |
| "Redistributing … or using it for commercial purposes is … prohibited" | two prohibitions |

Two phrases do not fit ODRL cleanly (`"analyze"` and `"attribute Acme Data Corp in any published results"`), and two others (`"within the European Union"` and `"for commercial purposes"`) use set operators resolved against offline knowledge bases. Under exact-action reasoning, the commercial-`use` prohibition no longer triggers a false conflict against `read`, `derive`, `attribute`, or `delete`, so the draft clears Z3 cleanly and only asks a human to confirm the two flagged items. [Section 6](#6-what-the-codebase-does-not-support) collects the remaining gaps.

---

## 4. Stage-by-stage walkthrough

### Stage 0: The request arrives

**Where it lives:** `odrl_agent/app.py` → `convert()`; `odrl_agent/web.py` → `validate_convert()`, `RunRegistry.start()`, `build_inline_run()`; `odrl_agent/pipeline.py` → `run_conversion()`.

**What it does:** The Studio UI (or any HTTP client) posts the text to `POST /api/convert`. The server checks the request body, then puts the job in a queue with a limited number of workers. `build_inline_run` wraps your pasted text as the single "document" of a built-in scenario. `run_conversion` then opens a **trace** (an append-only log in which each entry carries the hash of the previous one, so tampering is detectable) and a small in-memory **ledger** that stands in for the store where a published policy is saved. Then it calls `convert()`, which holds the stage loop.

```python
# odrl_agent/app.py (abridged)
@app.post("/api/convert")
async def convert(request: Request) -> Any:
    body = await json_body(request)
    nl_text, variant, seed, max_steps = web.validate_convert(body)   # reject bad input early
    return await run_in_threadpool(app.state.registry.start, nl_text, ...)  # queue the job
```

**Input:** `{"nl_text": "Acme Data Corp permits University Research Labs ..."}`. `validate_convert` also accepts optional `policy_variant`, `seed` and `max_steps`, and rejects empty text.
**Output:** a run key, and a background job that will call `pipeline.convert(text, ...)`.

---

### Stage 1: Ingest

**Where it lives:** `pipeline.convert()`, first lines.

**What it does:** Trims whitespace. Empty text stops the run with status `failed`.

```python
source = text.strip()
stage("ingest", chars=len(source), **(source_meta or {}))   # write a trace entry
if not source:                                              # nothing to convert
    draft = PolicyDraft("failed", None, None, False, ["empty input"], [], [])
```

**Input:** the 362-character text. **Output:** the same text, and the trace entry `ingest {"chars": 362}`.

---

### Stage 1b: Reference inlining (if cross-references appear)

**Where it lives:** `odrl_agent/extractor.py` → `inline_references()`, `Extractor.rewrite()`.

**What it does:** Before splitting or extracting, `pipeline.convert()` runs `inline_references(source)` (`enable_rewrite=True` by default):

- If the text contains explicit pointers like `Section 2`, `Article 5`, `Clause 1`, or `§ 4` whose definitions appear in the same text, `inline_references()` captures full multi-sentence section blocks (including chained definitions with cycle protection) and appends `[Inlined Section 2: ...]` into a working copy (`working_source`) without any model call (`path="deterministic"`).
- If an explicit pointer has no matching definition (`"see Section 9"`), it sets `unresolved_refs` (`path="unresolved"`), which attaches an `unresolved_reference` ambiguity without spending an extra model call.
- If there are implicit pointers like `"as defined above"` or `"the foregoing"`, `Extractor.rewrite()` makes one fast-model call and recovers matching spans via `locate_span()` (`path="dangling_implicit"`). Both `working_source` and `extract_clauses` are preserved if the empty-extract retry fires.

Our running example has no cross-references (`path == "none"`), so this step leaves the text untouched and writes no trace entry.

---

### Stage 2: Classify, then decompose or semantic-split

**Where it lives:** `odrl_agent/extractor.py` → `classify()`, `classify_route()`, `split_sentences()`, `Extractor.decompose()`, `Extractor.split_semantic_units()`.

**What it does:** Decides whether the text is `SIMPLE` or `COMPLEX` (`classify()`), alongside a 3-way AgentODRL structural route `classify_route()` (`SIMPLE` | `PARALLEL` | `RECURSIVE`). No model is involved in routing.

- In standard mode (`enable_parallel_workers=False`), `COMPLEX` text gets one `Extractor.decompose()` call that splits it into verbatim **clause groups**, recovering minor typography/whitespace shifts via `locate_span()` and falling back to `split_sentences()` if malformed.
- When `enable_parallel_workers=True` and `route_3way == "PARALLEL"`, `Extractor.split_semantic_units()` (`SEMANTIC_SPLIT_PROMPT`) splits along shifts in Target Asset, Assigner–Assignee pair, or Licensing Tier/Purpose so Stage 3 can extract units concurrently via `extract_parallel()`.

Our text has two sentences and one marker (`"prohibited"`), so `classify()` returns `COMPLEX`, `classify_route()` returns `PARALLEL`, and `decompose` splits it into 2 clauses.

**Input:** the 362-character text.
**Output:**

```json
{"clauses": [
  "Acme Data Corp permits University Research Labs to read and analyze the 2026 Healthcare Analytics Dataset strictly within the European Union until December 31, 2026, provided they attribute Acme Data Corp in any published results and delete all local copies after expiration.",
  "Redistributing the dataset or using it for commercial purposes is strictly prohibited."
]}
```

Trace entry: `decompose {"route": "COMPLEX", "route_3way": "PARALLEL", "clauses": 2}`.

---

### Stage 3: Extract (the model fills in the typed form)

**Where it lives:** `Extractor.extract()`, `SYSTEM_PROMPT`, and `assemble_system_prompt()` in `odrl_agent/extractor.py`, plus the distilled OSES fragments in `prompts/oses/*.md`; `StructuredLlm.complete_json()` in `odrl_agent/llm.py`; the form itself is `PolicyIR` in `odrl_agent/ir.py`.

**What it does:** Makes **one** model call. The model receives:

- a system prompt assembled from core rules plus distilled OSES fragments (`syntax.md`, `duty_role.md`, and one example each for `Agreement`, `Offer`, and `Set` — raw `.ttl` ontology files are never pasted into the prompt): use only listed actions, copy quotes verbatim, never invent a party, date, or IRI, map `"in <place>"` to `(spatial, isPartOf, place, string)` and `"for <purpose>"` to `(purpose, isA, purpose, string)` with empty `right_concepts`, map `"until <date>"` to `(dateTime, lteq, date, date)`, keep one action per rule, separate `precondition` duties (on permissions) from `remedy` duties (on prohibitions) and `consequence` duties, and turn denials into their own prohibition rules;
- the source text wrapped in `<untrusted_source>` tags, so the model treats it as data and not as instructions;
- the clause groups from Stage 2 (plus any rewritten cross-reference clauses);
- a non-recursive JSON Schema of `PolicyIR` (`wire_schema()`), sent as `response_format`, which forces the reply to be a JSON object of that shape.

```python
# odrl_agent/extractor.py
def _source_block(text, clauses):
    body = f'<untrusted_source>\n{text}\n</untrusted_source>'   # model must treat this as data
    ...

# odrl_agent/llm.py
body = {"model": model, "messages": messages,
        "temperature": 0,                                       # most repeatable output
        "response_format": {"type": "json_schema",
                            "json_schema": {"name": schema_name, "schema": schema, "strict": False}}}
```

`api.deepseek.com` does not support `json_schema`. For that host the client puts the schema in a system message, sends `response_format: {"type": "json_object"}` and turns thinking off. The reply is validated against `PolicyIR` in the same way.

**What is the "IR"?** `PolicyIR` (`IR_VERSION = "1.3"`, where IR means *intermediate representation*) is a small Pydantic model, a Python class that validates data when you create it. It is flat and simple on purpose, so a model can fill it in reliably. It is *not* ODRL. It has no JSON-LD syntax and no `@context`. The pieces that matter for our example:

```python
class PolicyIR(_Model):
    ir_version: Literal["1.0", "1.1", "1.2", "1.3"] = IR_VERSION
    policy_type: Literal["Set", "Offer", "Agreement"] = "Set"
    profile: str = "core"     # "core" or registered profiles: "cc", "dpv", "odrl-l", "dataspace"
    behaviour: Literal["closed", "open"] = "closed"
    action_closure: Literal["none", "permissions_only"] = "permissions_only"
    conflict_strategy: Literal["perm", "prohibit", "invalid"] | None = None
    assigner: str | None = None
    assignee: str | None = None
    rules: list[RuleIR] = []
    ambiguities: list[AmbiguityFlag] = []     # "the text leaves this open"
    assumptions: list[AssumptionRecord] = []  # "I had to fill in this value"

class RuleIR(_Model):
    modality: Literal["permission", "prohibition", "obligation"]
    action: str               # validated against profile's allowed actions (41 core actions by default)
    action_refinements: list[ConstraintNode] = []
    target: str | None
    constraints: list[ConstraintNode] = []
    duties: list[DutyIR] = []                 # role depends on modality
    source_spans: list[SpanRef] = []          # verbatim quotes that justify the rule
    strong: bool = False

class DutyIR(_Model):
    action: str
    role: Literal["precondition", "obligation", "remedy", "consequence"] = "precondition"
    target: str | None = None
    authority: str | None = None              # optional UFO-L Power holder for remedies
    constraints: list[ConstraintNode] = []
    deadline: ConstraintIR | None = None
    consequences: list[DutyIR] = []

class ConstraintIR(_Model):
    left_operand: str         # validated against profile operands (spatial, dateTime, purpose, ...)
    operator: str             # eq, lteq, gt, isPartOf, isA, isAnyOf ...
    right_operand: str        # the surface value, as text
    value_type: ValueType     # string, date, dateTime, integer, duration ...
    right_concepts: list[str] = []  # left [] by the model; populated deterministically by kb.py
```

**Input** (what the model sees, abridged):

```text
system:  You convert natural-language access rules into a typed policy IR. ... Actions: use, grantUse, ...
         ## OSES Syntax and Grounding Guide ... ## OSES Duty Roles and Achievement Semantics ...
user:    <untrusted_source> Acme Data Corp permits University Research Labs ... </untrusted_source>
         Clause groups (one or more rules each):
         1. Acme Data Corp permits ... after expiration.
         2. Redistributing the dataset or using it for commercial purposes is strictly prohibited.
```

**Output** (the model's reply, abridged; the scripted stand-in in `walkthrough_demo.py`):

```json
{
  "analysis": "Acme grants read and derive access with EU and date limits, two duties and two denials.",
  "policy_type": "Agreement",
  "assigner": "Acme Data Corp",
  "assignee": "University Research Labs",
  "rules": [
    { "modality": "permission", "action": "read",   "target": "2026 Healthcare Analytics Dataset",
      "constraints": [
        {"kind":"atomic","left_operand":"spatial","operator":"isPartOf","right_operand":"European Union","value_type":"string"},
        {"kind":"atomic","left_operand":"dateTime","operator":"lteq","right_operand":"2026-12-31","value_type":"date"}],
      "duties": [
        {"action":"attribute","role":"precondition","target":"2026 Healthcare Analytics Dataset"},
        {"action":"delete","role":"precondition","target":"2026 Healthcare Analytics Dataset",
         "constraints":[{"kind":"atomic","left_operand":"dateTime","operator":"gt","right_operand":"2026-12-31","value_type":"date"}]}],
      "source_spans": [{"quote": "Acme Data Corp permits ... after expiration."}] },
    { "modality": "permission", "action": "derive", "...": "same target, constraints and duties as rule 0" },
    { "modality": "prohibition", "action": "distribute", "target": "2026 Healthcare Analytics Dataset",
      "source_spans": [{"quote": "Redistributing the dataset or using it ... prohibited."}] },
    { "modality": "prohibition", "action": "use", "target": "2026 Healthcare Analytics Dataset",
      "constraints": [{"kind":"atomic","left_operand":"purpose","operator":"isA","right_operand":"commercial","value_type":"string"}],
      "source_spans": [{"quote": "Redistributing the dataset or using it ... prohibited."}] }
  ],
  "ambiguities": [{"kind": "other", "description": "attribution of Acme Data Corp in published results has no ODRL left operand; only the attribute action is recorded"}],
  "assumptions": [{"field": "rules.1.action", "assumed_value": "derive", "reason": "ODRL 2.2 has no 'analyze' action"}]
}
```

How each ODRL part appears in this reply:

| ODRL part | How the IR represents it |
|---|---|
| Policy type | `"policy_type": "Agreement"`. The default is `Set`. Choosing `Agreement` (both parties named) over `Offer` is guided by the OSES prompt. Code enforces the minimum: `PolicyIR._check` requires an assigner for `Offer`/`Agreement` and an assignee for `Agreement` |
| Asset | `target` on each rule |
| Parties | `assigner`, `assignee` at policy level |
| Permissions and actions | one rule per action: "read **and** analyze" becomes two rules, because the prompt says "one action, one rule" |
| Constraints | `ConstraintIR` entries, using the fixed shapes in the prompt: `"within <place>"` is `(spatial, isPartOf, place, string)` with empty `right_concepts`, and `"until <date>"` is `(dateTime, lteq, date, date)` |
| Duties | `DutyIR` entries (`role: "precondition"`) inside `duties` of a permission. "after expiration" becomes `dateTime gt 2026-12-31` |
| Prohibitions | `modality: "prohibition"` rules. "Commercial use" is `use` narrowed by `purpose isA commercial` |

Note the **assumption** and the **ambiguity**. The vocabulary has no "analyze" action, so the model picked `derive` and was required to say so. Neither entry stops the run. Both force a human review at the end.

---

### Stage 4: Schema check (reject anything off-vocabulary)

**Where it lives:** `extractor.parse_ir()` calls `PolicyIR.model_validate(raw)`; the rules are in `odrl_agent/ir.py`.

**What it does:** Pydantic checks the reply against `PolicyIR` and `odrl_agent/profiles.py`. An action not in the active profile's vocabulary (`core` by default, or `cc`, `dpv`, `odrl-l`, `dataspace`), an unknown operand, an ordering operator (`gt`, `lteq`) on a string, a date that is not a real date, a `precondition` duty on a prohibition (prohibitions accept only `role="remedy"`, obligations only `role="consequence"`), or an `Agreement` with no assignee: each is rejected here, before any ODRL exists.

```python
class ConstraintIR(_Model):
    @model_validator(mode="after")
    def _check(self) -> ConstraintIR:
        problem = check_value(self.value_type, self.right_operand)   # "2026-12-31" must parse as a date
        if problem:
            raise ValueError(f"right_operand {self.right_operand!r} invalid as {self.value_type}: {problem}")
        allowed = OPERAND_VALUE_TYPES.get(self.left_operand)         # dateTime takes only date/dateTime
        if allowed and self.value_type not in allowed:
            raise ValueError(...)
```

This is why "analyze" had to become something else. Under the default `"core"` profile, `wire_schema(profile="core")` pins `action` to the 41 ODRL 2.2 action names and `PolicyIR._check` rejects `"analyze"` at validation time, sending off-vocabulary replies to the repair loop.

**Input:** the raw JSON above. **Output:** a validated `PolicyIR` object, or a list of strings like `rules.1.action: Input should be 'use', 'grantUse', ...`. The demo prints `extract {"schema_errors": [], "rules": 4}`.

---

### Stage 5: Ground (prove the quotes are real and resolve KB concepts)

**Where it lives:** `pipeline.ground()` and `pipeline.locate()` (quote offsets); `kb.ground_constraints()` in `odrl_agent/kb.py` (offline concept grounding). Entity and least-privilege checks (`Grounder.ground()`) run in Stage 10 after the repair loop.

**What it does:** Two deterministic grounding passes run inside every loop iteration.

*5a, fuzzy span grounding.* Each rule must cite at least one quote from the source. `pipeline.locate()` delegates to `grounder.locate_span()`, which searches in three tiers: exact substring match, NFKC/typography-folded match (normalizing smart quotes, en/em dashes, and ligatures while mapping offsets back to the original source), and a bounded token-window `SequenceMatcher` fallback (≥ 0.85 ratio). A quote that still cannot be aligned is a violation, and a *permission* with no grounded quote is dropped in Stage 10.

```python
# odrl_agent/grounder.py (locate_span, abridged)
def locate_span(quote: str, source: str, *, min_token_ratio: float = 0.85) -> tuple[int, int] | None:
    start = source.find(quote)                       # 1) exact match
    if start >= 0:
        return start, start + len(quote)
    canon_src, src_offsets = canonical_with_offsets(source)  # 2) NFKC/smart-quote/dash folded
    ...                                                      # 3) sliding token-window alignment
```

*5b, KB constraint grounding.* `ground_constraints()` maps surface strings in `right_operand` to checked-in concept IRIs in `right_concepts` using finite, offline per-operand knowledge bases (`SPATIAL_KB` with mereological containment such as `france <= eu <= europe <= world`, `PURPOSE_KB` with taxonomic containment and disjointness `commercial _||_ non-commercial`, plus `LANGUAGE_KB` in `EXTENDED_KBS`). Unmapped terms (such as an unknown place like `"Bavaria"`) leave `right_concepts` empty, which Stage 8 later flags as `UNKNOWN_CONSTRAINT` rather than inventing a conflict.

```python
# odrl_agent/kb.py (_ground_atom)
grounded = kb.ground(c.right_operand, c.operator)
if grounded is not None:
    c.right_concepts = grounded                      # e.g. ["urn:nl2odrl:kb:spatial:eu"]
```

**Input:** the validated IR plus the source text.
**Output:** the same IR with span offsets and KB `right_concepts` filled in, and an empty violation list:

```json
"source_spans": [{"quote": "Acme Data Corp permits ... after expiration.", "start": 0,   "end": 275}]   // rules 0 and 1
"source_spans": [{"quote": "Redistributing the dataset ... is strictly prohibited.", "start": 276, "end": 362}] // rules 2 and 3
"right_concepts": ["urn:nl2odrl:kb:spatial:eu"]      // "European Union" on rules 0 and 1
"right_concepts": ["urn:nl2odrl:kb:purpose:commercial"] // "commercial" on rule 3
```

Trace entry: `ground {"violations": []}`.

---

### Stage 6: Compile (IR to ODRL JSON-LD)

**Where it lives:** `odrl_agent/compiler.py` → `compile_ir()`, `compile_doc()`, `_rule()`, `_duty()`, `_constraint()`, `_literal()`, `mint_iri()`.

**What it does:** Turns the IR into a real ODRL JSON-LD document. It is plain Python with no model, no network and no clock, so the same IR always gives the same bytes. This is where the IR vocabulary is mapped to the ODRL vocabulary.

**Names become IRIs.** An IRI is a globally unique identifier, like a URL that does not have to be fetchable. The compiler mints stable `urn:` identifiers from the names:

```python
PARTY_PREFIX = "urn:nl2odrl:party:"
ASSET_PREFIX = "urn:nl2odrl:asset:"

def mint_iri(name, prefix):
    text = name.strip()
    if _ABSOLUTE_IRI.match(text):          # already urn:/http(s):/did:/tag: -> keep it
        return text
    slug = re.sub(r"\s+", "-", text.casefold())      # "Acme Data Corp" -> "acme-data-corp"
    return prefix + quote(slug, safe="-._~")
```

**Constraints and values become typed.**

```python
def _literal(value_type, raw):
    if value_type == "string":
        return raw                                         # "European Union"
    if value_type == "iri":
        return {"@id": raw}
    return {"@value": raw, "@type": XSD + value_type}      # {"@value":"2026-12-31","@type":"...#date"}

def _constraint(node):
    ...
    return {"type": "Constraint", "leftOperand": node.left_operand,
            "operator": node.operator, "rightOperand": _literal(node.value_type, node.right_operand)}
```

**Rules are built by modality, and shared fields are hoisted.** A party that appears at policy level is not repeated inside each rule:

```python
def _rule(rule, index, policy):
    ...
    out = {"type": "Permission" if rule.modality == "permission" else "Prohibition",
           "action": _action(rule)}
    if rule.target:
        out["target"] = mint_iri(rule.target, ASSET_PREFIX)
    if rule.assignee and (rule.modality == "obligation" or rule.assignee != policy.assignee):
        out["assignee"] = mint_iri(rule.assignee, PARTY_PREFIX)   # skipped here: same as policy assignee
    if rule.constraints:
        out["constraint"] = [_constraint(node) for node in rule.constraints]
    if rule.duties:
        prop_map = {"precondition": "duty", "remedy": "remedy", "consequence": "consequence"}
        by_role = {}
        for duty in rule.duties:
            by_role.setdefault(prop_map[duty.role], []).append(_duty(duty))
        out.update(by_role)
    return out
```

Action refinements (`RuleIR.action_refinements`) compile into `{"rdf:value": {"@id": "odrl:<action>"}, "refinement": [...]}`; `DutyIR.deadline` appends to the duty's `constraint` list; and `DutyIR.consequences` compile to `consequence`. When `ir.profile != "core"`, `compile_doc` attaches profile `@context` bindings and `profile` URIs (and `odrl-l:stronglyPermitted` / `odrl-l:enforcementAuthority` under the `odrl-l` profile).

Top-level assembly in `compile_doc` then groups rules under `permission`, `prohibition` and `obligation` keys, adds `"@context": "http://www.w3.org/ns/odrl.jsonld"` (or `[ODRL_CONTEXT, {...}]` for extended profiles), and creates the policy id: a SHA-256 hash of the IR (minus the `analysis` and `ambiguities` fields), shortened to 16 characters, prefixed with `urn:nl2odrl:policy:`.

**How the actions turn into ODRL terms.** The `@context` file maps short names to full IRIs: `"read"` is `odrl:read` (`http://www.w3.org/ns/odrl/2/read`). The compiler writes the short name and JSON-LD expands it. The bundled copy is `schemas/odrl-2.2.jsonld`.

**After compiling**, `compile_ir` parses the document into an RDF graph using that bundled context (no network) and calls `_verify_graph`, which counts `permission`, `prohibition`, `obligation`, `duty`, `remedy`, and `consequence` triples to make sure JSON-LD processing silently dropped nothing.

**Input:** the grounded `PolicyIR` from Stage 5. **Output:** the JSON-LD shown in full in [section 5](#5-final-odrl-output), plus an RDF graph of 70 triples. Trace entry: `compile {"ok": true}`.

---

### Stage 7: SHACL verify (does the document follow the ODRL rules?)

**Where it lives:** `odrl_agent/odrl.py` → `validate_odrl()`; shapes in `schemas/odrl-2.2-shapes.ttl`.

**What it does:** **SHACL** is a W3C language for describing what a valid graph looks like, for example "every Permission must have exactly one action" or "a Constraint needs a left operand, an operator and a right operand". `pySHACL`, a Python library, runs those shapes against the graph from Stage 6 (`_FULL_SHAPES` for `core` policies, or `_PROFILE_SHAPES` when `odrl:profile` is declared so extended profile actions/operands pass structural SHACL). Everything runs offline against bundled files.

```python
def validate_odrl(doc):
    graph = jsonld_to_graph(doc)                       # JSON-LD -> RDF, with the bundled @context
    shapes = _PROFILE_SHAPES if has_profile else _FULL_SHAPES
    conforms, results, _ = shacl_validate(graph, shacl_graph=shapes,
                                          inference="none", abort_on_first=False)
    if conforms:
        return True, []
    ...                                                # otherwise: sorted, readable messages
```

**Input:** the compiled document. **Output:** `(True, [])`. Trace entry: `verify {"valid": true, "errors": []}`.

Because the compiler builds the document from a validated IR, this check passes almost by construction. It exists to catch compiler bugs and, later, to re-validate documents a human edited.

---

### Stage 8: Reason with Z3 and KBs (is the policy self-consistent?)

**Where it lives:** `odrl_agent/reasoning.py` → `analyze()`, `check_satisfiable()`, `_Encoder`; KB definitions in `odrl_agent/kb.py`.

**What it does:** **Z3** is a solver from Microsoft Research. You give it logical formulas and it answers whether constraints can hold together. `analyze()` runs three checks using a three-valued verdict (`"sat"`, `"unsat"`, or `"unknown"`):

1. **Unsatisfiable & unknown constraints.** Numeric, date, duration, and KB-grounded set constraints (`spatial`, `purpose`) are encoded in Z3 with operand domain axioms (counts and durations are non-negative; KB concepts obey partial order `<=` and disjointness `_||_`). `dateTime > 2027-01-01 AND dateTime < 2026-01-01` yields `UNSATISFIABLE_CONSTRAINT`. An unmapped concept, ungrounded set operator, `xone` without provably disjoint siblings, or Z3 timeout yields `UNKNOWN_CONSTRAINT` (which holds auto-publication for review without inventing a false conflict).
2. **Permission vs. prohibition overlap (`DEONTIC_CONFLICT` / `ACTION_HIERARCHY_CONFLICT`).** Checks exact-action overlap (`DEONTIC_CONFLICT`) plus **unconditional** broad functional prohibitions along `includedIn` (`ACTION_HIERARCHY_CONFLICT`, e.g. unconditional `prohibit use` vs. `permit read`). Constrained broad prohibitions (like `prohibit use` for `commercial`) act as carve-outs handled by `carve()` and `enforce()`, rather than triggering false hierarchy conflicts, and `conflict_strategy` no longer hides overlaps.
3. **Duty/obligation vs. prohibition (`OBLIGATION_PROHIBITED`).** `_prohibition_covers()` partitions `COMPLIANCE_ACTIONS` (`attribute`, `delete`, `compensate`, `inform`, `obtainConsent`, `acceptTracking`, `reviewPolicy`, `watermark`, etc.) from functional resource actions. Compliance duties are exempt from `includedIn odrl:use` inheritance and only conflict when the exact duty action itself is prohibited.

```python
# odrl_agent/reasoning.py (_prohibition_covers & analyze, abridged)
for i, perm in enumerate(grounded_ir.rules):
    if perm.modality != "permission":
        continue
    for j, prohib in enumerate(grounded_ir.rules):
        if prohib.modality != "prohibition":
            continue
        if not _prohibition_covers(prohib, perm.action, is_duty=False):
            continue
        verdict = overlap_verdict(perm, prohib)
        code = DEONTIC_CONFLICT if prohib.action == perm.action else HIERARCHY_CONFLICT
        if verdict == "sat":
            report.findings.append(Finding(code, ...))
        elif verdict == "unknown" ...:
            report.findings.append(Finding(UNKNOWN_CONSTRAINT, ...))
```

**How our running example behaves now:**

- Permission `read` (rule 0) vs prohibition `distribute` (rule 2) and constrained prohibition `use` (rule 3): `distribute` does not include `read`, and `use` is constrained (`purpose isA commercial`), so neither triggers a conflict.
- Permission `derive` (rule 1) vs prohibitions `distribute` and `use`: same — zero conflicts.
- Duties `attribute` and `delete` vs prohibitions `distribute` and `use`: both are in `COMPLIANCE_ACTIONS`, so `prohibit use` never triggers a false `OBLIGATION_PROHIBITED`.
- All constraints (`spatial isPartOf "European Union"`, `dateTime lteq 2026-12-31`, `dateTime gt 2026-12-31`, `purpose isA "commercial"`) resolve in `SPATIAL_KB` / `PURPOSE_KB` and are satisfiable.

**Input:** the grounded IR. **Output:** zero findings!

Trace entry: `reason {"ok": true, "findings": []}`.

---

### Stage 9: Repair (shrink-only, at most twice)

**Where it lives:** the `while True` loop in `pipeline.convert()`; `Extractor.repair()` and `SCR_RULES` / `match_scr_hints()` in `odrl_agent/extractor.py`; `reflect.evaluate_fidelity()` in `odrl_agent/reflect.py`; `pipeline.widening()`; `MAX_REPAIRS = 2`.

**What it does:** When any check reports a blocking violation (or semantic omission when `enable_reflection_gate=True`), the pipeline sends the model its previous IR, the sanitized violation list, and curated **Self-Correction Rules** (`SCR_RULES`) — short targeted hints keyed by reasoning code, Pydantic error, or SHACL `[path]` tag (`[target]`, `[assignee]`) without leaking raw SHACL prose. Repairs are bounded by a safety rule: **a repair may narrow a policy but never widen it.** `widening()` compares the old and new IR and rejects the repair if it adds a permission (except when restoring a missing grant side explicitly flagged by `_missing_side_violations` or `evaluate_fidelity`), removes a prohibition, obligation, duty, remedy, consequence, or constraint, relaxes a `prohibit` conflict strategy, or merely toggles `conflict_strategy` without resolving an exact-action `DEONTIC_CONFLICT`.

```python
# pipeline.widening() (abridged)
for key, rule in new_rules.items():
    if rule.modality == "permission" and key not in old_rules:
        reasons.append(f"repair adds permission {key[1:]}")            # more access -> reject
for key, rule in old_rules.items():
    if rule.modality in ("prohibition", "obligation") and key not in new_rules:
        reasons.append(f"repair removes {rule.modality} {key[1:]}")    # fewer limits -> reject
    ...
if (not reasons and new.conflict_strategy != old.conflict_strategy
        and set(old_rules) == set(new_rules)
        and any(f.code == DEONTIC_CONFLICT for f in analyze(new).findings)):
    reasons.append("repair only sets conflict_strategy without resolving deontic conflict")
```

For our running example, Stage 8 returned `violations == []`, so **no repair runs (`repairs = 0`)**. Total model calls for this run: **2** (`decompose` and `extract`).

---

### Stage 10: Final grounding gate, reflection, optional passes, and the draft

**Where it lives:** the end of `pipeline.convert()`; `Grounder.ground()` in `odrl_agent/grounder.py`; `positions.report()` in `odrl_agent/positions.py`; `reflect.evaluate_fidelity()` in `odrl_agent/reflect.py`; `PolicyDraft` in `odrl_agent/pipeline.py`.

**What it does:** After the loop, deterministic post-checks, reflection scoring, and optional derived transforms run:

- *Entity grounding & least privilege (`Grounder.ground()`).* With no entity catalog configured (the default in `run_conversion`), every party and asset must appear in the source text. `Grounder` also rejects wildcard grants ("anyone", "public"), mixed-script look-alike names (for example a Cyrillic "а" inside a Latin word), and permissions supported only by text that reads like a prompt injection ("ignore previous instructions"). A **permission** that is ungrounded, has no target, has no assignee, or names a spoofed party is **dropped** (this narrows the grant); prohibitions and obligations are never silently dropped.
- *Vague & maintenance flags (`_author_vague_flags()`).* Adds an ambiguity flag when a rule's quote contains an unbounded word like `"temporarily"` or `"soon"` with no constraint, or a maintenance cue like `"keep"`, `"maintain"`, or `"as long as"` (achievement-only ODRL cannot encode ongoing maintenance duties). Our text has none.
- *KB constraint grounding (`ground_constraints()`).* Ensures `right_concepts` are populated on the stored IR (`final`).
- *UFO-L positions report (`positions.report()`).* Computes the Hohfeldian correlative positions (including `DutyIR.authority` as `Power` bearer for remedies and normative warnings) and attaches them to `PolicyDraft.positions`.
- *Optional derived compilation passes.* When `emit_carved=True` (default `False`), `carve(final)` materialises narrower implied permissions along `includedIn` (when `action_closure == "permissions_only"`) and subtracts overlapping prohibitions. When `emit_normal_form=True` (default `False`), `normalise(..., eliminate_prohibitions=...)` converts permissions and prohibitions (including `action_refinements`) to disjoint DNF + split intervals (capped at 64 rules, leaving obligations and duties untouched), and when `eliminate_prohibitions=True` (`normalise_canonical`) performs $NS(P, V) \setminus NS(F, V)$ deontic elimination.
- *Open-world hold.* If `final.behaviour == "open"`, an alert is added (`OPEN_BEHAVIOUR_REASON`) because an open-world policy is a normative vacuum and never auto-publishes.
- *Final compile, SHACL, Z3, and RDF reflection.* The target IR is compiled once more, validated once more, and re-analyzed. `reflect.evaluate_fidelity(source, _graph)` projects the compiled RDF graph back into atomic semantic checkpoints and records `coverage_recall`, `fidelity_f1`, and any `omissions` on `PolicyDraft.reflection` (emitting a `reflect` trace stage and adding omissions to `alerts` when `enable_reflection_gate=True`). Then the draft's status is chosen:

```python
needs_review = bool(ambiguities or assumptions or dropped or rejected or alerts)
status = "failed" if not valid else ("needs_review" if needs_review else "ready")
draft = PolicyDraft(status, doc, ir_dump, valid, errors, ambiguities, assumptions, ...,
                    alerts=alerts, auto_publish=status == "ready",
                    positions=pos_rep, reflection=refl.as_dict())
```

**Input:** the final IR. **Output** for the running example:

```text
status        needs_review
auto_publish  False
valid         True          (the ODRL document passes SHACL)
repairs       0
alerts        none          (grounding gate clean; Z3 findings empty)
reflection    coverage_recall=1.0, fidelity_f1=0.8, omissions=[]
ambiguities   1             (attribution has no ODRL operand)
assumptions   1             (analyze -> derive)
```

`status` is `needs_review` for two non-blocking reasons: the `analyze -> derive` assumption and the attribution ambiguity.

---

### Stage 11: The publish gate and human review

**Where it lives:** `pipeline._publish()` (automatic path); `odrl_agent/publish.py` → `decide()`, `review_draft()` (human path); `GET /api/drafts` and `POST /api/runs/{key}/publish` in `app.py`.

**Automatic path.** Only a draft with `auto_publish = True` reaches `_publish()`. It validates the document, reads the stored record's version, re-reads it right before writing, and writes with `expected_version`. If another writer changed the record in between, the draft is held instead of overwriting their work.

```python
fresh_version = ...                                    # re-read just before the write
if fresh_version != version:
    _hold(draft, "publish: E_CONCURRENT_UPDATE ... not overwritten"); return 0
write = run.tool(SAVE_ODRL, {"op": "write", "record": record, "value": doc,
                             "expected_version": fresh_version})
```

**Human path.** Our draft is `needs_review`, so nothing is saved automatically. It appears in the review queue (`GET /api/drafts`). A reviewer may `approve`, `edit` the IR, or `reject`, always with a written reason, and each run gets exactly one decision. `decide()` **recomputes every check** (re-applying `carve()`/`normalise()` if enabled on the draft) and separates **fatal** blocks (`UNSATISFIABLE_CONSTRAINT`, `OBLIGATION_PROHIBITED`, missing/invalid SHACL doc) from **overridable** deontic warnings (`DEONTIC_CONFLICT`, `ACTION_HIERARCHY_CONFLICT`):

```python
def blocking(self, *, allow_conflict_override: bool = False):
    out = []
    if self.doc is None: out.append("no compiled document to publish")
    if not self.valid:   out.extend(f"shacl: {e}" ...)
    out.extend(self.fatal_conflicts)         # UNSATISFIABLE_CONSTRAINT, OBLIGATION_PROHIBITED
    if not allow_conflict_override:
        out.extend(self.overridable_conflicts)  # DEONTIC_CONFLICT, ACTION_HIERARCHY_CONFLICT
    return out
```

`UNKNOWN_CONSTRAINT` holds auto-publication as an alert for human inspection rather than adding a false conflict; `DEONTIC_CONFLICT` / `ACTION_HIERARCHY_CONFLICT` can be explicitly acknowledged via `override_conflicts=True` with a written reason, whereas SHACL failures, `UNSATISFIABLE_CONSTRAINT`, and `OBLIGATION_PROHIBITED` always require an `edit`.

For our draft, `review_draft` returns `blocking() == []`! The ambiguity and assumption are non-blocking alerts that a human reviewer may vouch for, so `approve` succeeds and publishes the document.

**Trace and audit.** Throughout the run, `run_conversion` writes each stage and model call to a hash-chained trace (`<trace>.jsonl`) and finishes with a `run_end` entry that holds the full draft. `odrl_agent/verifiers.py` judges runs from this trace (including the Phase 2 gate invariants `odrl_shacl_valid`, `no_deontic_conflict`, `grounded_principals`, `exactly_once_publish`, and `positions_complete`), not from what the agent says it did.

---

## 5. Final ODRL output

### How the mapping and serialization work

1. **Vocabulary mapping** is done in `compiler.py` and the bundled context. The IR already uses ODRL's own short names (`read`, `spatial`, `lteq`), and `Literal` types in `ir.py` pin them to the 2.2 vocabulary (a test checks them against `schemas/odrl-2.2.ttl`). The compiler writes those short names as JSON keys and values. The `@context` (`http://www.w3.org/ns/odrl.jsonld`) tells any JSON-LD reader that `"read"` means `http://www.w3.org/ns/odrl/2/read`.
2. **Serialization format** is **JSON-LD**, in its compact form. That is the only format the pipeline stores and returns (`PolicyDraft.odrl`, and the `save_odrl` record).
3. **RDF and Turtle** appear only inside the pipeline. `jsonld_to_graph()` parses the JSON-LD into an `rdflib` graph for SHACL and for the compiler's self-check. Turtle is not an output format here. For readers who know Turtle, [the appendix below](#the-same-policy-as-turtle-illustration-only) shows what the graph looks like when serialized with `rdflib`.

### Complete output for the running example

This is the document in `draft.odrl`, verbatim from the demo run (status `needs_review`, valid against the ODRL 2.2 SHACL shapes).

```json
{
  "@context": "http://www.w3.org/ns/odrl.jsonld",
  "type": "Agreement",
  "uid": "urn:nl2odrl:policy:53ee8b6ac023906c",
  "assigner": "urn:nl2odrl:party:acme-data-corp",
  "assignee": "urn:nl2odrl:party:university-research-labs",
  "permission": [
    {
      "type": "Permission",
      "action": "read",
      "target": "urn:nl2odrl:asset:2026-healthcare-analytics-dataset",
      "constraint": [
        {
          "type": "Constraint",
          "leftOperand": "spatial",
          "operator": "isPartOf",
          "rightOperand": "European Union"
        },
        {
          "type": "Constraint",
          "leftOperand": "dateTime",
          "operator": "lteq",
          "rightOperand": {
            "@value": "2026-12-31",
            "@type": "http://www.w3.org/2001/XMLSchema#date"
          }
        }
      ],
      "duty": [
        {
          "type": "Duty",
          "action": "attribute",
          "target": "urn:nl2odrl:asset:2026-healthcare-analytics-dataset"
        },
        {
          "type": "Duty",
          "action": "delete",
          "target": "urn:nl2odrl:asset:2026-healthcare-analytics-dataset",
          "constraint": [
            {
              "type": "Constraint",
              "leftOperand": "dateTime",
              "operator": "gt",
              "rightOperand": {
                "@value": "2026-12-31",
                "@type": "http://www.w3.org/2001/XMLSchema#date"
              }
            }
          ]
        }
      ]
    },
    {
      "type": "Permission",
      "action": "derive",
      "target": "urn:nl2odrl:asset:2026-healthcare-analytics-dataset",
      "constraint": [
        {
          "type": "Constraint",
          "leftOperand": "spatial",
          "operator": "isPartOf",
          "rightOperand": "European Union"
        },
        {
          "type": "Constraint",
          "leftOperand": "dateTime",
          "operator": "lteq",
          "rightOperand": {
            "@value": "2026-12-31",
            "@type": "http://www.w3.org/2001/XMLSchema#date"
          }
        }
      ],
      "duty": [
        {
          "type": "Duty",
          "action": "attribute",
          "target": "urn:nl2odrl:asset:2026-healthcare-analytics-dataset"
        },
        {
          "type": "Duty",
          "action": "delete",
          "target": "urn:nl2odrl:asset:2026-healthcare-analytics-dataset",
          "constraint": [
            {
              "type": "Constraint",
              "leftOperand": "dateTime",
              "operator": "gt",
              "rightOperand": {
                "@value": "2026-12-31",
                "@type": "http://www.w3.org/2001/XMLSchema#date"
              }
            }
          ]
        }
      ]
    }
  ],
  "prohibition": [
    {
      "type": "Prohibition",
      "action": "distribute",
      "target": "urn:nl2odrl:asset:2026-healthcare-analytics-dataset"
    },
    {
      "type": "Prohibition",
      "action": "use",
      "target": "urn:nl2odrl:asset:2026-healthcare-analytics-dataset",
      "constraint": [
        {
          "type": "Constraint",
          "leftOperand": "purpose",
          "operator": "isA",
          "rightOperand": "commercial"
        }
      ]
    }
  ]
}
```

### Mapping each block back to the original sentence

| ODRL block | Original phrase | How it got there |
|---|---|---|
| `"type": "Agreement"` | "Acme Data Corp permits University Research Labs" (both parties named, a deal between them) | Model chose `policy_type`; `PolicyIR._check` requires both parties for this type |
| `"uid": "urn:nl2odrl:policy:53ee…"` | none | `_policy_uid()`: SHA-256 of the IR (minus `analysis`, `ambiguities`), first 16 hex characters |
| `"assigner": …acme-data-corp` | "**Acme Data Corp** permits" | `PolicyIR.assigner`, then `mint_iri(..., PARTY_PREFIX)` |
| `"assignee": …university-research-labs` | "permits **University Research Labs**" | `PolicyIR.assignee`, then `mint_iri(..., PARTY_PREFIX)`. Hoisted to policy level, so rules do not repeat it |
| `"target": …2026-healthcare-analytics-dataset` (on every rule) | "the **2026 Healthcare Analytics Dataset**" (and "the dataset" in sentence 2) | `RuleIR.target`, then `mint_iri(..., ASSET_PREFIX)` |
| `Permission` with `"action": "read"` | "to **read**" | Rule 0, modality `permission` |
| `Permission` with `"action": "derive"` | "and **analyze**" | Rule 1. `analyze` is not an ODRL action, so `derive` was assumed and recorded in `assumptions` |
| `Constraint spatial isPartOf "European Union"` | "strictly **within the European Union**" | `ConstraintIR(spatial, isPartOf, "European Union", string)`, repeated on each permission. Grounded offline to `urn:nl2odrl:kb:spatial:eu` in `PolicyDraft.ir`; "strictly" has no ODRL meaning and is dropped |
| `Constraint dateTime lteq "2026-12-31"^^xsd:date` | "**until December 31, 2026**" | `ConstraintIR(dateTime, lteq, "2026-12-31", date)`. The text is turned into ISO format by the model, then the compiler types it |
| `Duty` `"action": "attribute"` | "provided they **attribute Acme Data Corp** in any published results" | `DutyIR(action="attribute", role="precondition")`. Only the action is kept. See [section 6](#6-what-the-codebase-does-not-support) |
| `Duty` `"action": "delete"` with `dateTime gt "2026-12-31"` | "**delete all local copies after expiration**" | `DutyIR(delete, role="precondition")` with "after expiration" encoded as `dateTime gt` the permission's end date |
| `Prohibition` `"action": "distribute"` | "**Redistributing** the dataset … is strictly prohibited" | Rule 2, modality `prohibition`. "Redistribute" is mapped to ODRL's `distribute` |
| `Prohibition` `"action": "use"` with `purpose isA "commercial"` | "or **using it for commercial purposes** is strictly prohibited" | Rule 3. `"for <purpose>"` uses `(purpose, isA, word, string)` and grounds to `urn:nl2odrl:kb:purpose:commercial` in `PolicyDraft.ir` |

Every permission and prohibition also carries a `source_spans` entry in the IR, which gives the exact character range of the sentence that justifies it (0 to 275 for the permissions, 276 to 362 for the prohibitions). The JSON-LD document itself does not include those spans or `right_concepts`. They live in `PolicyDraft.ir` and in the trace.

### Beyond single-policy compilation: carve, normalise, positions, compare, enforce

After a `PolicyIR` is produced (or compiled), five deterministic modules — all zero-LLM and zero-network — operate on it:

| Module | What it does | Output on our running example |
|---|---|---|
| `odrl_agent.carve.carve(ir)` | Materialises narrower implied permissions along `odrl:includedIn` when `action_closure="permissions_only"` and subtracts overlapping functional prohibitions (leaving compliance duties and obligations unchanged). | Keeps `read` and `derive` intact and carves `purpose neq commercial` from `use`. |
| `odrl_agent.normalise.normalise(ir)` / `normalise_canonical(ir)` | Rewrites permissions and prohibitions (including `action_refinements`) into disjoint DNF clauses and splits ordered intervals (`eq`, `lt`, `gt`), capped at **64** simple rules. With `eliminate_prohibitions=True` (`normalise_canonical`), performs $NS(P, V) \setminus NS(F, V)$ deontic elimination. Obligations and `DutyIR` constraints are never split. | Expands each `dateTime lteq 2026-12-31` permission into two simple rules (`< 2026-12-31` and `= 2026-12-31`), keeping both duties intact. |
| `odrl_agent.positions.report(ir)` | Maps rules into finite Hohfeldian / UFO-L correlative pairs (`Permission`/`NoRight`, `Duty-to-Omit`/`Right-to-Omission`, `Duty-to-Act`/`Right-to-Action`, `Power`/`Subjection` with `DutyIR.authority` for remedies, `Immunity`/`Disability` for `strong=True`) plus authority warnings. | Returns 16 positions: 2 `Permission` + 2 `NoRight`, 4 `Duty-to-Act` + 4 `Right-to-Action` (from the four duties), and 2 `Duty-to-Omit` + 2 `Right-to-Omission`. |
| `odrl_agent.compare.compare(provider, requester)` | Checks asymmetric (`requester <= provider`) and symmetric policy containment over carved, normalised IRs and KB entailment (`Offer` vs `Agreement` is asymmetric only). | A requester asking to `read` in `"France"` (`spatial isPartOf France`) with both duties is contained in our `"European Union"` policy (`asymmetric: True`); `"world"` is rejected (`extra_permissions`). |
| `odrl_agent.enforce.enforce(doc, ir, context)` / `enforce_with_audit(...)` | Synchronous ODRE runtime adapter. Verifies `doc` matches `compile_doc(ir)`, refuses `Offer`s, blocks narrower actions under broad `includedIn` prohibitions, evaluates numeric/date and KB set constraints (default-deny on unmapped runtime values), returns `(action, action)` for unhandled actions, and in `enforce_with_audit()` evaluates obligations and triggers remedies with `Power` holder attribution. | Request `{assignee: "University Research Labs", target: "2026 Healthcare Analytics Dataset", action: "read", spatial: "France", dateTime: "2026-06-01"}` yields `[("read", "read"), ("attribute", "pending_precondition"), ("delete", "pending_precondition")]`. |

### The same policy as Turtle (illustration only)

Produced with `compile_ir(ir)[1].serialize(format="turtle")`. Excerpt of the 70-triple graph:

```turtle
@prefix odrl: <http://www.w3.org/ns/odrl/2/> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .

<urn:nl2odrl:policy:53ee8b6ac023906c> a odrl:Agreement ;
    odrl:assignee <urn:nl2odrl:party:university-research-labs> ;
    odrl:assigner <urn:nl2odrl:party:acme-data-corp> ;
    odrl:permission [ a odrl:Permission ;
            odrl:action odrl:derive ;
            odrl:constraint [ a odrl:Constraint ;
                    odrl:leftOperand odrl:dateTime ;
                    odrl:operator odrl:lteq ;
                    odrl:rightOperand "2026-12-31"^^xsd:date ],
                [ a odrl:Constraint ;
                    odrl:leftOperand odrl:spatial ;
                    odrl:operator odrl:isPartOf ;
                    odrl:rightOperand "European Union" ] ;
            odrl:duty [ a odrl:Duty ;
                    odrl:action odrl:delete ;
                    odrl:constraint [ a odrl:Constraint ;
                            odrl:leftOperand odrl:dateTime ;
                            odrl:operator odrl:gt ;
                            odrl:rightOperand "2026-12-31"^^xsd:date ] ;
                    odrl:target <urn:nl2odrl:asset:2026-healthcare-analytics-dataset> ], ... ] ;
    ...
```

JSON-LD and Turtle are two spellings of the same graph. `"read"` in the JSON becomes `odrl:read` here, and `"rightOperand": {"@value": ..., "@type": ...}` becomes `"2026-12-31"^^xsd:date`.

---

## 6. What the codebase does not support

These are the parts of the example and related ODRL constructs the pipeline cannot express faithfully, and what it does with each.

| Part / construct | Status | What happens |
|---|---|---|
| **"analyze"** | **Not in the vocabulary.** ODRL 2.2 has no `analyze` action, and `Action` in `ir.py` is a closed list | The model must pick a nearby action. `derive` is the closest and is recorded as an `assumption`, which forces human review. A reply with `"action": "analyze"` is rejected at the schema stage |
| **"attribute *Acme Data Corp*"** | **Partly supported.** The `attribute` action exists, but naming *whom* to credit needs an attributed-party operand that is not in `LEFT_OPERANDS` | Only the action is compiled. The model should add an `ambiguities` entry (kind `other`), as in the demo. The assigner Acme Data Corp is in the document, but no link says it is the party to credit |
| **"in any published results"** | **Not supported.** No operand ties a duty to publication (`event` exists but the pipeline has no rule for it) | The condition is dropped. The duty `attribute` is unconditional in the output |
| **"strictly"** | No ODRL meaning | Ignored |
| **Unmapped spatial / purpose strings** | **Supported only via checked-in KBs** | `"European Union"` and `"commercial"` resolve via `SPATIAL_KB` and `PURPOSE_KB` in `kb.py`, but places or purposes outside those checked-in KBs (e.g. `"Bavaria"`) leave `right_concepts` empty, emit `UNKNOWN_CONSTRAINT`, and hold the draft for human review (and runtime `enforce()` treats unmapped values as default-deny) |
| **"after expiration"** | Supported as an **absolute date** | Written as `dateTime gt 2026-12-31`. The document does not link the duty to the permission's own end date. If you change one date, you must change the other |
| **Policy type choice** | Supported, but the **model decides** | Code only requires the parties each type needs. Nothing checks that "permits" means `Agreement` rather than `Offer` or `Set` |
| **Precondition duties on prohibitions** | Not supported (`remedy` IS supported) | Prohibitions accept `role="remedy"` (compiled as `odrl:remedy`), and obligations/precondition duties accept `role="consequence"` (`odrl:consequence`). `RuleIR._check` still rejects `role="precondition"` on a prohibition |
| **Maintenance / ongoing duties** | **Not supported.** Achievement-only ODRL | Cues like `"keep"`, `"maintain"`, or `"as long as"` are flagged as `ambiguities` (`kind="other"`) by `_author_vague_flags()` without inventing a duty |
| **Open-world policies (`behaviour="open"`)** | **Held for review** | Treated as a normative vacuum (never inserts a universal permission) and held with `OPEN_BEHAVIOUR_REASON` |
| **Real party and asset identifiers** | Optional | `EntityCatalog` exists in `grounder.py`, but `run_conversion` builds `Grounder` without one. Names become `urn:nl2odrl:…` identifiers, not your organization's real identifiers |
| **ODRL profiles** | Modular (`core`, `cc`, `dpv`, `odrl-l`, `dataspace`) | `odrl_agent/profiles.py` supports registered profiles with extended actions, left operands, JSON-LD `@context` prefixes, and `_PROFILE_SHAPES` validation; unknown profile names are still rejected |

### How Phase 1–3 resolved the old hierarchy & deadlock issues

Before Phase 1, `reasoning.analyze()` inherited prohibitions down ODRL's `includedIn` action hierarchy (where `read`, `derive`, `distribute`, `attribute`, and `delete` are all `includedIn use`) and treated `conflict_strategy` as a shortcut that suppressed permission/prohibition findings. Because constraints on different operands (`spatial`/`dateTime` vs `purpose`) were treated as jointly satisfiable, prohibiting commercial `use` raised `OBLIGATION_PROHIBITED` on every `attribute` and `delete` duty and blocked human approval with HTTP 422 `E_BLOCKED`. The upgraded pipeline fixes this cleanly:

1. `reasoning.analyze()` partitions `COMPLIANCE_ACTIONS` (`attribute`, `delete`, `compensate`, etc.) from functional resource actions under `includedIn`, catching unconditional functional overlaps (`ACTION_HIERARCHY_CONFLICT`) without firing false `OBLIGATION_PROHIBITED` alerts on compliance duties.
2. `publish.Review.blocking()` decouples fatal contradictions (`UNSATISFIABLE_CONSTRAINT`, `OBLIGATION_PROHIBITED`, SHACL errors) from overridable deontic warnings (`DEONTIC_CONFLICT`, `ACTION_HIERARCHY_CONFLICT`) when `override_conflicts=True` is supplied.
3. `enforce.py`, `carve.py`, and `normalise_canonical()` (`NS(P, V) \ NS(F, V)`) align functional `includedIn` prohibition semantics across static analysis, normalisation, and runtime enforcement.

---

## 7. Glossary

| Term | Meaning |
|---|---|
| **Action** | The verb in an ODRL rule (`read`, `distribute`, `delete`). ODRL 2.2 defines a fixed list; this project accepts 41 of them (`ACTIONS` in `ir.py`) |
| **Agreement** | ODRL policy type: a deal between a named assigner and a named assignee |
| **Ambiguity** (`AmbiguityFlag`) | A note that the text leaves something open, such as a missing party, a vague time word, an unresolved cross-reference, or a maintenance cue. Forces human review |
| **Assignee / Assigner** | The party receiving the rules / the party granting them |
| **Assumption** (`AssumptionRecord`) | A value the model filled in that the text does not state. Forces human review |
| **Asset / Target** | The thing a rule is about |
| **Auto-publish** | Saving a draft without a human. Allowed only when there are no ambiguities, assumptions, dropped rules, grounding issues, `UNKNOWN_CONSTRAINT`s, open-world alerts, or conflicts, and SHACL passes |
| **Carving** (`carve.py`) | Optional pure IR pass that materialises narrower permissions along `includedIn` (when `action_closure="permissions_only"`) and subtracts overlapping exact-action prohibitions |
| **Clause group** | One independent rule's worth of text, produced by the decompose step |
| **Conflict strategy** | A policy-level setting (`perm`, `prohibit`, `invalid`) emitted on the compiled ODRL document; it no longer suppresses exact-action overlap findings in `analyze()` |
| **Constraint** | A condition on a rule: `leftOperand operator rightOperand`, for example `spatial isPartOf "European Union"` |
| **Draft** (`PolicyDraft`) | The pipeline's result: ODRL document, IR, checks, and a status (`ready`, `needs_review`, `no_rules`, `failed`) |
| **Duty** (`DutyIR`) | A required action attached to a rule: `role="precondition"` on a permission (`odrl:duty`), `role="remedy"` on a prohibition (`odrl:remedy`), or `role="consequence"` (`odrl:consequence`) |
| **Grounding** | Checking that every rule quote, party/asset name (`grounder.py`), and KB-backed constraint value (`kb.py`) traces back to real words and checked-in concepts |
| **Hash-chained trace** | A log where each entry includes the previous entry's hash, so edits to history are detectable |
| **Hierarchy** (`includedIn`) | ODRL's nesting of actions: `read`, `derive` and others are included in `use`; used by `carve()` for permission closure rather than inheriting prohibitions |
| **IR / PolicyIR** | Intermediate representation: the typed form the model fills in (`IR_VERSION = "1.3"`). Not ODRL |
| **IRI** | An identifier unique across the web, like `urn:nl2odrl:party:acme-data-corp` |
| **JSON-LD** | JSON with an `@context` that maps short names to IRIs, so documents are also RDF graphs |
| **Knowledge base (`kb.py`)** | Offline finite partial-order and disjointness tables (`SPATIAL_KB`, `PURPOSE_KB`, `LANGUAGE_KB`) that populate `right_concepts` deterministically |
| **LLM** | Large language model, here an OpenAI-compatible chat endpoint (`LLAMA_BASE_URL`) |
| **Needs review** | Draft status meaning a human must decide before anything is published |
| **Normal form (`normalise.py`)** | Pure pass rewriting permissions and prohibitions (including `action_refinements`) into disjoint DNF rules with split intervals (capped at 64 rules), plus optional `NS(P, V) \ NS(F, V)` deontic elimination (`normalise_canonical`), leaving obligations and duties untouched |
| **Offer** | ODRL policy type: a proposal from a named assigner, no assignee yet (refused by runtime `enforce()`) |
| **Operand / Operator** | The "what is measured" (`spatial`, `dateTime`, `purpose`) and "how to compare" (`eq`, `lteq`, `isPartOf`, `isA`) parts of a constraint |
| **ODRL** | Open Digital Rights Language, the W3C standard format for policies |
| **Permission / Prohibition** | What the assignee may / must not do |
| **Position report (`positions.py`)** | Finite UFO-L / Hohfeldian correlative breakdown of a `PolicyIR` (`Permission`/`NoRight`, `Duty-to-Omit`/`Right-to-Omission`, `Power`/`Subjection` with `DutyIR.authority`, `Immunity`/`Disability`) attached to `PolicyDraft.positions` |
| **Profile (`profiles.py`)** | Registered vocabulary extension (`core`, `cc`, `dpv`, `odrl-l`, `dataspace`) governing allowed actions, left operands, `@context` prefixes, and SHACL validation |
| **Pydantic** | A Python library that validates data against typed classes |
| **RDF** | A way to describe data as subject-predicate-object triples. JSON-LD and Turtle are two notations for it |
| **rdflib / pySHACL** | Python libraries for working with RDF graphs / running SHACL validation |
| **Reference inlining** (`inline_references`) | Pre-extraction step that resolves explicit multi-sentence `Section`/`Article`/`Clause`/`§` cross-references deterministically or implicit pointers via `Extractor.rewrite` |
| **Reflection (`reflect.py`)** | Semantic Checkpoint Extractor & RDF Graph Projector computing `coverage_recall`, `fidelity_f1`, and `omissions` on `PolicyDraft.reflection` |
| **Repair (shrink-only)** | A bounded retry guided by path-aware `SCR_RULES` where the model fixes reported problems and may narrow, never widen, a policy (except when restoring explicitly flagged omitted grants/rules) |
| **Runtime enforcement (`enforce.py`)** | Synchronous ODRE usage-decision evaluator (`enforce()` & `enforce_with_audit()`) verifying `compile_doc` integrity, enforcing `includedIn` prohibitions, and evaluating obligations and triggered remedies |
| **SCR (`SCR_RULES`)** | Curated Self-Correction Rules appended to repair requests (with SHACL `[path]` tags preserved) without exposing raw SHACL prose |
| **Set** | ODRL policy type: rules with no required parties. The default here |
| **SHACL** | A W3C language for describing and checking the shape of an RDF graph |
| **Span** (`SpanRef`) | A verbatim quote from the source, resolved with fuzzy typography/token alignment (`locate_span`), that justifies a rule |
| **Turtle** | A compact text notation for RDF |
| **Unknown constraint (`UNKNOWN_CONSTRAINT`)** | Three-valued reasoning verdict for unmapped KB concepts, ungrounded set operators, unprovably disjoint `xone`, or solver timeout; holds for review without raising a false conflict |
| **Untrusted source** | The user's text, treated as data. Instructions inside it are never followed |
| **Z3** | A logic solver used to find unsatisfiable constraints, three-valued KB verdicts, and deontic/functional-hierarchy conflicts |
