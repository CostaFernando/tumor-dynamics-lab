# Tumor Dynamics Lab

A local research workbench for predicting drug-combination responses and selecting informative cancer-screening experiments with fewer revealed measurements.

The ALMANAC pilot imports real measured dose matrices, compares uncertainty-based and random acquisition, and evaluates a fixed ranking on reserved drug pairs. It preserves original-scale normalized growth, an explicit measurement-budget proxy and reproducible campaign evidence. The authoritative specification is [issue #12](https://github.com/CostaFernando/tumor-dynamics-lab/issues/12).

## Run locally

Install Node.js 22+, pnpm 11.25.0, Python 3.12+ and uv:

```sh
pnpm install --frozen-lockfile
uv sync --frozen
pnpm demo
pnpm dev
```

Open `http://127.0.0.1:3000`. `pnpm demo` installs an explicitly fictional screening panel for checking software behavior. For the real pilot, obtain the official ALMANAC archive and follow [data import and campaign execution](docs/almanac-pilot.md). Data, metadata and artifacts persist under `data/` (or `TDL_DATA_DIR`), outside Git. One local user and one worker are supported on macOS/Linux.

## Research workflow

1. Import an audited, immutable screening snapshot through the CLI.
2. Fix efficacy, admissible doses, pair-grouped partitions, seeds and budget before creating a campaign.
3. Run automatically or advance one acquisition round at a time. Each strategy sees only its own acquired responses.
4. Inspect development-validation recovery curves, dose predictions, selected measurements and uncertainty diagnostics.
5. Lock a completed protocol to evaluate reserved final pairs, then export evidence and paired results.

The default functional criterion is an exploratory `PercentGrowth <= 50`; normalized growth is distinct from viability, cell death, single-agent benefit and synergy. A matrix is ranked by its minimum predicted response across eligible doses. Budget counts unique reported response measurements, including available shared single-agent references once; it does not reconstruct unreported physical well costs or money.

The baseline is a CPU random-forest ensemble using drug identity, dose and cell-line identity. Its spread is an uncalibrated uncertainty estimate. Synthetic demonstrations establish software behavior, and a small real-data pilot does not establish biological generalization or clinical utility. GDSC, BATCHIE, molecular representations, deep architectures and Hopfield extensions follow this pilot.

## Architecture

| Component | Responsibility |
| --- | --- |
| Next.js / TypeScript | Campaign configuration, history and evidence interface |
| FastAPI / Python | Validated HTTP API and generated OpenAPI contract |
| Python scientific package | Source preparation, prediction, acquisition and evaluation |
| Python worker | Persistent execution independent of browser lifetime |
| SQLite and immutable local files | Campaign queue, checkpoints and input snapshots |
| pnpm + uv + Turborepo | Language workspaces and coordinated commands |

Scientific execution is available independently through Python and the CLI. The stack remains unchanged from the original lineage-forecasting release. Historical lineage inputs and API/CLI functionality remain readable separately; the main UI now centers on screening.

## Documentation and checks

- [ALMANAC pilot, provenance and operating instructions](docs/almanac-pilot.md)
- [Domain glossary](GLOSSARY.md) and [architecture decisions](docs/adr/)
- [Implementation specification](https://github.com/CostaFernando/tumor-dynamics-lab/issues/12)
- [Development commands](docs/development.md)
- [Historical lineage release specification](https://github.com/CostaFernando/tumor-dynamics-lab/issues/1)

```sh
pnpm check
pnpm test
pnpm build
```

Regenerate the TypeScript contract with `pnpm api:generate` after API changes. Specifications and implementation tickets live in GitHub Issues; the repository holds domain, architecture and operational documentation.

## License

Original project code and documentation are available under the [MIT license](LICENSE). External datasets, models and third-party materials retain their own terms; public availability is not unrestricted redistribution permission. Real datasets are acquired separately and excluded from Git.
