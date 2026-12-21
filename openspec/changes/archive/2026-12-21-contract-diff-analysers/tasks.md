## 1. Contract diff analysers
- [x] 1.1 Red: a removed required response field and a proto renumber give a hint; an added optional field and a new proto field give nothing.
- [x] 1.2 Rebuild base text from the PR's patch, and run oasdiff and buf sandboxed with pinned config and no external refs.
- [x] 1.3 Wire contract hints into the scan stage and the api-design lens.
- [x] 1.4 Pin both tools in the Action image and document them under static_analysis.
