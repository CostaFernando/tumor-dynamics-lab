# Tumor Dynamics Lab

A research workbench for predicting drug-combination responses and selecting informative experiments in cancer.

## Language

**Screening campaign**:
A sequence of experimental selections aimed at learning treatment responses and identifying effective drug combinations within a defined candidate set and measurement budget.

**Retrospective acquisition**:
Selection of previously measured experiments whose results are initially hidden and become available for learning only after selection.
_Avoid_: New laboratory experiment as a synonym

**Acquisition round**:
One selection of experimental measurements followed by revelation of their results and an update of the predictor.

**Functional response**:
A measured effect of treatment on cell growth or viability in a defined assay and experimental context.
_Avoid_: Molecular response, synergy as synonyms

**Acquisition unit**:
A complete measured drug-pair dose matrix for one cell line and source experiment, with related replicates kept together and required controls and shared measurements accounted for explicitly.
_Avoid_: Individual dose row as a synonym

**Normalized growth**:
Cell growth expressed relative to the reference measurements defined by the assay. ALMANAC PercentGrowth uses a time-zero reference and is distinct from viability and percentage cell death.

**Efficacy criterion**:
A rule fixed before a screening campaign that identifies a sufficiently strong functional response within its declared assay and admissible doses.
_Avoid_: Synergy as a synonym

**Drug-pair holdout**:
An evaluation partition that excludes an entire unordered drug pair from training, keeping its doses, replicates and measurements across cell lines together.

**Acquisition pool**:
Previously measured experimental candidates whose responses are hidden until selected for learning within a campaign.

**Independent evaluation set**:
Reserved observations used to assess predictions whose responses cannot enter model training or experimental acquisition.

**Matrix ranking score**:
The lowest predicted normalized growth among a dose matrix's predeclared admissible combination doses, with lower values ranked first.

**Effective matrix**:
A dose matrix with at least one predeclared admissible combination dose whose observed functional response meets the campaign's efficacy criterion.

**Admissible dose**:
A measured treatment concentration eligible for a campaign under rules fixed before execution. Eligibility alone does not establish clinical feasibility or safety.

**Retrospective measurement budget**:
A proxy for experimental resources based on the unique reported response measurements revealed during a campaign, accounting for shared measurements once and tracking available controls explicitly.
_Avoid_: Exact laboratory well count, monetary cost as synonyms

**Identity-based response baseline**:
A reference predictor using drug identities, doses and cell-line identity to estimate functional response without chemical or molecular features.

**Ensemble disagreement**:
Variation among predictions from an ensemble, used as an uncertainty estimate whose calibration must be evaluated.
_Avoid_: Calibrated uncertainty as a synonym

**Recall at K**:
The fraction of all effective matrices in an evaluation set that occur among the first K ranked matrices. It is undefined when the evaluation set has no effective matrices.

**Precision at K**:
The fraction of the first K ranked matrices that meet the efficacy criterion, using the actual number ranked when fewer than K are available.

**Recovery curve**:
Recall at a fixed K as a function of cumulative revealed measurement budget, evaluated on a fixed independent set of matrices.

**Paired campaign comparison**:
A comparison of acquisition strategies using identical partitions, initial measurements, predictor settings and random seeds, with each strategy learning only from its own acquisitions.

**Lineage**:
A group of cells sharing an experimentally identified ancestry. A lineage can contain multiple cell states.
_Avoid_: Cell state, cell type as synonyms for lineage

**Cell state**:
A description of a cell's measured biological characteristics, initially focused on gene expression. A state can occur across multiple lineages.
_Avoid_: Lineage as a synonym

**Observed proportion**:
A group's fraction of the cells observed in a specified sample. An increase in this fraction does not establish an increase in absolute abundance.
_Avoid_: Absolute abundance, growth as synonyms

**Absolute abundance**:
The number of cells in a defined population, distinct from the fraction captured in a sample.
_Avoid_: Observed proportion as a synonym

**Forecast**:
A prediction of later observations using only information available at a specified cutoff, within a supported experimental setting.
_Avoid_: Hypothetical treatment simulation as a synonym

**Forecasting cutoff**:
The latest observation time whose measurements may inform a forecast.

**Baseline predictor**:
A simple forecasting method used as a reference for assessing whether more complex methods improve prediction.

**Last observed composition**:
A baseline prediction that preserves the latest observed lineage proportions at future times.

**Trend extrapolation**:
A baseline prediction that extends earlier changes in relative composition while preserving valid proportions.

**Synthetic dataset**:
Artificially generated observations used for demonstrations and controlled tests. Performance on them does not establish biological validity.

**Culture**:
An experimental cell population maintained under a defined treatment history and sampled over time. Separate cultures are not automatically biologically independent.

**Treatment schedule**:
The timing of treatment exposure and withdrawal for a culture, including treatment identity and dose when known.

**Non-detection**:
No cells from a particular lineage were observed in a sample. This does not establish that the lineage is absent from the culture.
_Avoid_: Extinction as a synonym

**Unknown ancestry**:
The category of observed cells whose lineage could not be identified. It is not itself a biological lineage.

**Experiment snapshot**:
A fixed version of experimental observations and their associated metadata used as a research input.

**Forecast run**:
A recorded forecasting attempt defined by its experiment snapshot, culture, cutoff, method and settings, together with its outcome.

**Evaluation observation**:
A later measurement withheld from a predictor and used to assess its forecast.

**Previously unseen lineage**:
A lineage identified in an evaluation observation but absent from all input observations available to the predictor. Its ancestry is identified, unlike cells categorized as unknown ancestry.

**Total variation distance**:
Half the sum of absolute differences between predicted and observed proportions over the same exhaustive categories. It ranges from zero for identical compositions to one for disjoint compositions.

**Target time**:
A later sampling time for which a forecast is made and compared with a held-out observation.
