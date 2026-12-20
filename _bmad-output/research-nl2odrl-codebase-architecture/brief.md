# Codebase Research Brief

- **Commit:** `e5b1bff6458b3718b259c79682457ba5fe239d99` (`e5b1bff`)
- **Branch:** `develop`
- **File budget per analyzer question:** 15
- **History budget per historian question:** 10
- **Validation level:** `normal`
- **Excluded paths (leave out of every search and diff):** `_bmad/`, `_bmad-output/`, `docs/`, `.ua/`, `.archify/`

## Questions

1. *(how)* How does a natural-language policy move through IR extraction, grounding, compilation, ODRL generation, reasoning, verification, remediation, and strict mode?
2. *(how / what touches)* How do LLM invocation, prompt packs, DSPy optimization, tool adapters, `netguard`, and `chaos` work, and what touches `policies/`, `prompts/`, and `scenarios/`?
3. *(where / how)* Where do the HTTP API, CLI, persistence, publishing, instrumentation, and observability live, and how do they use `schemas/`?
4. *(how)* How do benchmark generation, pinning, oracles, metrics, and regression gates run locally and in CI?
5. *(how / what touches)* How do `ui/` and `ui-react/` communicate with the backend, and what touches the HTTP routes they consume?
6. *(how / what touches)* How is the codebase tested, and what do `tests/scripted_llm.py`, `tests/conftest.py`, and `tests/fixtures/` exercise?
