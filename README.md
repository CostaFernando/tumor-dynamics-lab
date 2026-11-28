# Tumor Dynamics Lab

Given a tumor culture sampled through day 7, how well can we forecast its lineage proportions on days 14 and 21? This local research workbench compares two baseline predictors, keeps future measurements out of the forecast, and saves each prediction alongside the evidence used to score it.

## A forecast you can inspect

In the synthetic demo, the first method carries the day-7 proportions forward. The second extrapolates recent changes with damping. Holding the proportions fixed produced the lower error at both horizons in this example.

| Baseline | Day 14 error | Day 21 error |
| --- | ---: | ---: |
| Last observed composition | 0.200 | 0.350 |
| Damped trend extrapolation | 0.243 | 0.401 |

Error is total variation distance between forecast and observed composition. Zero indicates an exact match. Both forecasts use the same cutoff, culture and sampling scope. The demo uses fictional counts to exercise the software. Biological validation on real experiments remains future work.

- **Forecasting.** The [predictors](packages/science/src/tumor_dynamics/forecasting.py) take observations available by the cutoff. A [regression test](packages/science/tests/test_forecasting.py) passes future measurements directly to the predictor and checks that it rejects them.
- **Evaluation.** Lineage D first appears after the cutoff. The [evaluator](packages/science/src/tumor_dynamics/evaluation.py) accounts for that lineage when scoring the forecast. The [end-to-end test](packages/science/tests/test_evaluation.py) verifies that D never enters the saved prediction.
- **Reproducibility.** Each run records its input snapshot, configuration, method version and outcome. [Worker lifecycle tests](packages/science/tests/test_lifecycle.py) cover cancellation, interruption and retry. A run can be reopened locally or downloaded as an [evidence bundle](docs/evidence-export.md).

## Quick start

Install Node.js 22+, pnpm 11.25.0, Python 3.12+ and uv, then run:

```sh
pnpm install --frozen-lockfile
uv sync --frozen
pnpm demo
pnpm dev
```

Open `http://127.0.0.1:3000`. Dependencies and local assets must be installed before offline execution. The [release guide](docs/release-verification.md) describes production startup, offline checks and Docker persistence. The Docker image, separate-service workflow, persistent storage and evidence downloads have also been verified; the release guide distinguishes native offline isolation from the normal Compose network scope.

To explore the table in the workbench, select the demo culture, use day 7 as the cutoff, and choose days 14 and 21 as targets. Run each baseline with its default settings. To inspect the underlying checks from the command line, run the focused tests after installation.

```sh
uv run pytest -q packages/science/tests/test_forecasting.py packages/science/tests/test_trend.py packages/science/tests/test_evaluation.py
```

## Scientific scope

- A lineage identifies shared ancestry; a cell state describes measured biological characteristics. These are separate dimensions.
- Observed proportions describe sampled composition. They do not establish absolute cell growth, and non-detection does not establish extinction.
- Predictions use observations available by the cutoff. Held-out measurements and newly detected lineage identities enter evaluation separately.
- Synthetic demonstrations exercise software behavior; biological validation requires real experiments and an appropriate evaluation protocol.

The longer-term research direction includes temporal cancer datasets such as SUM159PT, Watermelon and TS543. Dataset adapters, gene-expression forecasting and learned models follow the first release. This is a research project; clinical treatment selection is outside its scope.

## Architecture

| Component | Responsibility |
| --- | --- |
| Next.js / TypeScript | Research interface and visual comparisons |
| FastAPI / Python | Validated HTTP API and OpenAPI contract |
| Python scientific package | Dataset validation, eligibility, predictors and evaluation |
| Python worker | Persistent execution independent of the browser |
| SQLite and local files | Metadata, queue, immutable snapshots and results |
| pnpm + uv + Turborepo | Language workspaces and coordinated development commands |

The TypeScript API client is generated from the Python API contract. The scientific package runs independently through the CLI and tests. The supported installation uses one local user and one worker on macOS/Linux.

## Documentation

- [First-release specification and accepted design decisions — issue #1](https://github.com/CostaFernando/tumor-dynamics-lab/issues/1)
- [Domain glossary](GLOSSARY.md)
- [Architecture decisions](docs/adr/)
- [Issue tracker conventions](docs/agents/issue-tracker.md)
- [Triage labels](docs/agents/triage-labels.md)
- [Domain documentation conventions](docs/agents/domain.md)
- [Agent entry point](AGENTS.md)

Specifications and implementation tickets live in GitHub Issues. The repository holds enduring vocabulary, architecture decisions and operational documentation.

## Data and reproducibility

Prepared inputs begin with experiment metadata and lineage counts per sample; full expression matrices are optional. Imports create immutable local snapshots. Each run identifies its input snapshot, method version, cutoff, settings and outcomes.

Local datasets, run artifacts, databases, exports and credentials are excluded from Git. Small synthetic fixtures can be versioned under `fixtures/`. Dataset redistribution permissions are checked separately from the project license.

## License

Original project code and documentation are available under the [MIT license](LICENSE). External datasets and third-party materials retain their own terms.
