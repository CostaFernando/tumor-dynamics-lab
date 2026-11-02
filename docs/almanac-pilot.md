# ALMANAC screening pilot

The application is being redirected from lineage forecasting to functional-response prediction and retrospective drug-combination screening. The authoritative implementation specification is [issue #12](https://github.com/CostaFernando/tumor-dynamics-lab/issues/12). The existing release and its evidence remain historical software verification, not validation of this new workflow.

The accepted scope is tracked in [issue #12](https://github.com/CostaFernando/tumor-dynamics-lab/issues/12). Enduring trade-offs are recorded in ADRs 0005–0007 and canonical terms in the root glossary. This guide documents source preparation, execution and interpretation.

## Source

The [official NCI ALMANAC page](https://wiki.nci.nih.gov/spaces/NCIDTPdata/pages/338237347/NCI-ALMANAC) links the November 2017 [raw archive](https://wiki.nci.nih.gov/download/attachments/338237347/ComboDrugGrowth_Nov2017.zip) and [field dictionary](https://wiki.nci.nih.gov/download/attachments/338237347/ALMANAC_DataFields.txt). The raw CSV contains experiment, lab, plate, cell, drug sample, concentration/unit, validity and response fields. Drug sample numbers do not identify independent biological replicates. Matrices need not have the same number of dose points.

A local read-only audit on 2026-11-02 verified ZIP integrity and SHA-256 `69367a8b654908ebf70a752548c8d240fda2b751336eff0241a5986628696100`. The archive contains 3,686,475 CSV records, including 373,161 Breast Cancer records across six named cell lines and 5,339 distinct NSC pairs (including single-agent encodings). All breast records in this audit had validity flag Y. This establishes source coverage, not biological independence, model performance or a finalized pilot panel.

The original archive and locally imported research inputs must remain outside Git. Availability and attribution do not imply unrestricted redistribution.

## Import the real pilot

Obtain the raw ZIP from the official link above and keep it outside Git. For the small panel exercised during development, use the following fixed NSC identities and cells; the identities were selected from source coverage, without using response values:

```sh
uv run tdl almanac-import /path/to/ComboDrugGrowth_Nov2017.zip \
  --cell MCF7 --cell MDA-MB-468 \
  --drug 122819 --drug 13875 --drug 141540 --drug 19893 \
  --drug 3088 --drug 34462 --drug 45388 --drug 71423 \
  --drug 752 --drug 79037 --drug 82151 --drug 8806
```

This subset contains 66 unordered pairs, 132 source-experiment/cell matrices and 1,188 combination-response rows. Matching single-agent rows are retained in source context. Audit counts describe all eligible source rows encountered, not only controls attached to selected matrices. Blank inactive-drug fields in monotherapy rows are valid source encodings. Repeated plates within one source experiment remain in the same acquired matrix; source plate and drug sample metadata remain attached to measurements.

The optional `--max-pairs` limit defaults to 100 and follows source identity/order. For a meaningful unseen-pair test, prefer a compact explicit drug panel to a source-prefix selection dominated by one compound. Initial pair selection uses an identity-only coverage heuristic within its configured fraction; predictions explicitly flag any drugs or cell lines still absent from training. Such predictions also involve unseen identities and must be interpreted separately from pure unseen-pair transfer.

The snapshot hash includes the source checksum, prepared observations, audit and limitations. Identical imports are idempotent; changed preparation creates a different snapshot. The browser receives only summary metadata, not the hidden source responses.

## Execute and inspect

Start `pnpm dev` to run the API, worker and browser. Configure the campaign in the browser. The default budget is 10,000 unique reported response measurements, including initial training cost; creation rejects a budget below the starting cost. One round selects one affordable matrix per strategy and seed. Shared monotherapy records are charged once; aggregate control/time-zero references do not imply known well costs.

For independent CLI execution, save a protocol such as this outside the repository, replacing the snapshot identity with the import output:

```json
{
  "snapshot_id": "REPLACE_WITH_64_CHARACTER_SNAPSHOT_HASH",
  "mode": "step",
  "rounds": 10,
  "seeds": 5,
  "seed": 2026,
  "efficacy_threshold": 50.0,
  "top_k": 10,
  "max_measurements": 10000,
  "max_molar": null,
  "fractions": [0.2, 0.4, 0.2, 0.2]
}
```

```sh
uv run tdl campaign /path/to/protocol.json
uv run tdl worker --once
uv run tdl campaign-action CAMPAIGN_ID inspect
uv run tdl campaign-action CAMPAIGN_ID advance
uv run tdl worker --once
```

Automatic campaigns continue until their round, pool or budget limit. Step campaigns pause after each round. Closing the browser does not cancel a queued or running job. Cancellation uses guarded persistent transitions; retry creates a new attempt with the same immutable protocol. An interrupted screening worker is marked failed when the next worker obtains screening ownership, preserving checkpoint evidence.

```sh
uv run tdl campaign-action CAMPAIGN_ID finalize
uv run tdl campaign-action CAMPAIGN_ID export --output /path/to/evidence.zip
```

All seeds share one final pair holdout; seed variation applies only within the remaining development data. This prevents one seed’s training or acquisition evidence from exposing another seed’s final outcomes. Finalization is allowed only after completion, once per attempt. It replays saved acquisitions against the reserved final set with the protocol fixed. Exploration uses development-validation scores; final labels never return to training or acquisition. The evidence ZIP includes protocol, partitions, seeds, selected measurements, predictions, metrics, source identity and runtime versions captured with the attempt. Runtime or method-setting changes prevent execution/finalization; create a new attempt in the new environment. Archive entries use fixed timestamps so repeated exports of unchanged records are byte-identical. It excludes the complete hidden source oracle. Reproduction therefore requires obtaining the original source separately.

## Interpretation of metrics

Recall@K divides effective matrices found in the first K positions by all effective matrices in the fixed evaluation panel. Precision uses the actual number ranked when fewer than K are present. No-effective panels have undefined recall and recovery area. Recovery area uses a right-continuous step curve over the budget range achieved by both paired strategies; a newly evaluated score becomes available only after its acquisition cost. A zero-width common range has undefined area.

Response error is measured in original PercentGrowth units. Mean ensemble spread and empirical coverage of plus/minus 1.96 ensemble standard deviations are descriptive diagnostics; they are not calibrated predictive intervals. Matched single-agent benefit compares observed combination response at the displayed dose with the better matched monotherapy response. It is neither a predicted benefit nor a synergy score.

The per-seed paired final areas and their differences describe training/acquisition variation conditional on one shared final panel; the seeds are not independent test panels. Keep exploratory, synthetic and final results distinct. Inspect errors and unrepresented identities before interpreting an apparent gain.

## Local verification on 2026-11-02

The corrected shared-final-holdout protocol was executed on the 66-pair, two-cell panel above using the default five seeds, ten acquisition rounds, threshold 50 and K=10. Its snapshot identity was `c1d56fbf08b10e30b3c6f296a58728e78734382d3f6bdf35ce47a8de2f86d016`; campaign `c4564e3bb0f640769ab2b2ee241edcb2` and its evidence ZIP remain in ignored local storage. Each final trace ended at 396 reported measurements. Final rankings contained no drug or cell identities absent from their training data.

The mean paired normalized recovery-area difference, uncertainty minus random, was approximately −0.00455. This small exploratory software pilot did not demonstrate an advantage for uncertainty sampling; it is not biological validation or a confirmatory doctoral result. Earlier local development attempts used a per-seed final partition and are labeled historical/unverified; their scores must not be used as blinded final comparisons.

The browser workflow was exercised through creation, worker execution, pause, advance and finalization, including selected-dose inspection. Desktop and 390-pixel mobile layouts were inspected; mobile had no document-level horizontal overflow. Synthetic regression tests separately cover source preparation, grouping, pair isolation, cross-seed final blinding, no-effective panels, cancellation/retry, export redaction and frozen provenance.
