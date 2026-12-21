## 1. Red Step

- [x] 1.1 Add eval fixtures `weakened-assertion`, `skipped-test`, `deleted-test` and `rewritten-expectation`, and the silent controls `rewritten-expectation-stated`, `renamed-test` and `deleted-with-code`; add structural tests in `tests/evals/test_fixtures.py` and watch the intent ones fail
- [x] 1.2 Add failing prompt tests for both tests surfaces and both intent surfaces in `tests/engine/test_prompt.py`, and a reflection test in `tests/engine/test_reflect.py`

## 2. Implementation

- [x] 2.1 Add `engine/weak_tests.py` with the shared pattern ids; extend `prompt._WEAK_TESTS` and `prompt._INTENT_SECTION`
- [x] 2.2 Extend `reflect._REFLECT_SYSTEM` so a weakened, skipped or deleted test is judged from both sides of the diff
- [x] 2.3 Let eval manifests carry `title` and `description` into `PRContext`
- [x] 2.4 Update `docs/explanation/what-gets-reviewed.md`, AGENTS.md and the llms files; fold the requirements into the living specs with anchors

## 3. Benchmark

- [ ] 3.1 Add the `breadth-validated-v3.2` suite to lgtmaybe-benchmarks: weakened tests paired with legitimate edits across seven languages
- [ ] 3.2 Run the recommended models on v3.2 and confirm recall on the new targets improves over the release before this change
- [ ] 3.3 Run the same models on v3.1 and confirm the clean pass rate and false-positive count do not regress
- [ ] 3.4 Archive this change once 3.2 and 3.3 pass
