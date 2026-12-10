# Multi-root acceptance fixture

Related: [reference issue #7](https://github.com/brainboxemb/reference.cad.ci/issues/7). This is an acceptance fixture, not a second CI implementation.

| Root | Profile | Fixture |
|---|---|---|
| lib/ | Library | Small Python API and unit test |
| cad/ | Catalog | Parametric model input and independent expected geometry values |
| tool/ | Tool | Small command-line program and unit test |

Root ci.yml owns repository policy and project locations. Common modules and workflows remain at the repository root. Each project owns its own ci.yml, build.yml and product files. Project-local ci.yml files declare local paths only; repository branch and publication policy must not be duplicated. Local build.yml selects tasks without enumerating model files. The reference must discover and execute them using the appropriate existing product tooling.

Required output isolation: build/<scope>/<project>/ and the matching site scope/project routes. No root may overwrite another root's evidence. Root change selection, shared changes, branch validation, multiple simultaneous failures, and single-root compatibility must be verified. No live CAD geometry is claimed by this minimal data fixture; engine-backed acceptance comes later.

Current status: initial fixture; shared multi-root planner and execution are not yet qualified. The existing snapshot acceptance workflow is unchanged.
