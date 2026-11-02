"use client";
import type { components } from "@tdl/api-client";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useState } from "react";
import {
  NativeSelect,
  NativeSelectOption,
} from "@/components/ui/native-select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
type Campaign = components["schemas"]["CampaignRecord"];
type Point = components["schemas"]["RecoveryPoint"];
type Action = "advance" | "cancel" | "retry" | "finalize";
const number = (value: number | null | undefined, digits = 2) =>
  value == null ? "Undefined" : value.toFixed(digits);

function RecoveryCurve({
  series,
  k,
}: {
  series: { label: string; points: Point[] }[];
  k: number;
}) {
  const all = series.flatMap((s) => s.points);
  if (!all.length) return null;
  const min = Math.min(...all.map((p) => p.budget));
  const max = Math.max(...all.map((p) => p.budget));
  const x = (budget: number) =>
    60 + ((budget - min) / Math.max(1, max - min)) * 580;
  const y = (recall: number) => 210 - recall * 170;
  return (
    <figure className="recovery-figure">
      <svg
        viewBox="0 0 700 270"
        role="img"
        aria-label={`Recall at ${k} versus cumulative measurement budget`}
      >
        {[0, 0.25, 0.5, 0.75, 1].map((v) => (
          <g key={v}>
            <line x1="60" x2="640" y1={y(v)} y2={y(v)} stroke="#d8e0da" />
            <text x="45" y={y(v) + 4} textAnchor="end">
              {v}
            </text>
          </g>
        ))}
        {series.map((s, i) => {
          const valid = s.points.filter((p) => p.recall != null);
          return (
            <path
              key={s.label}
              d={valid
                .map((p, j) =>
                  j
                    ? `H${x(p.budget)} V${y(p.recall!)}`
                    : `M${x(p.budget)},${y(p.recall!)}`,
                )
                .join(" ")}
              fill="none"
              stroke={i ? "#b4743c" : "#216d62"}
              strokeWidth="3"
            />
          );
        })}
        <text x="60" y="232">
          {min}
        </text>
        <text x="640" y="232" textAnchor="end">
          {max}
        </text>
        <text x="350" y="258" textAnchor="middle">
          Cumulative reported measurements revealed
        </text>
      </svg>
      <figcaption>
        {series.map((s, i) => (
          <span
            key={s.label}
            className="curve-legend"
            style={{ color: i ? "#b4743c" : "#216d62" }}
          >
            ● {s.label}
          </span>
        ))}{" "}
        · Recall@{k}. Undefined panels have no recall curve.
      </figcaption>
    </figure>
  );
}

export function ScreeningEvidence({
  selected,
  busy,
  action,
  traceIndex,
  setTraceIndex,
  view,
  setView,
}: {
  selected: Campaign;
  busy: boolean;
  action: (action: Action) => Promise<void>;
  traceIndex: number;
  setTraceIndex: (index: number) => void;
  view: "development" | "final";
  setView: (view: "development" | "final") => void;
}) {
  const [showAll, setShowAll] = useState(false);
  const trace =
    selected?.traces[Math.min(traceIndex, selected.traces.length - 1)];
  const finalTrace = selected?.final_results?.find(
    (t) => t.seed === trace?.seed && t.strategy === trace?.strategy,
  );
  const points =
    view === "final" && finalTrace ? finalTrace.points : (trace?.points ?? []);
  const latest = points.at(-1);
  const series = trace
    ? ["uncertainty", "random"].map((strategy) => ({
        label: strategy,
        points:
          (view === "final" && selected?.final_results
            ? selected.final_results
            : selected?.traces
          )?.find((t) => t.seed === trace.seed && t.strategy === strategy)
            ?.points ?? [],
      }))
    : [];

  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>Recorded campaign</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="snapshot-id">{selected.id}</p>
          <div className="row">
            <strong role="status">{selected.status}</strong>
            <span className="muted small">
              {selected.configuration.rounds} rounds ·{" "}
              {selected.configuration.seeds} seeds · growth ≤{" "}
              {selected.configuration.efficacy_threshold}
            </span>
          </div>
          <p className="muted small">
            Snapshot {selected.configuration.snapshot_id.slice(0, 12)} ·{" "}
            {selected.method_version}. Editing the draft does not change this
            attempt.
          </p>
          {selected.error && <p role="alert">{selected.error}</p>}
          {selected.protocol_version !== "shared-final-pair-holdout-v2" && (
            <p className="notice">
              Historical development attempt: this protocol predates the shared
              final holdout and cannot support a blinded final comparison.
              Create a new campaign.
            </p>
          )}
          <div className="row campaign-actions">
            {selected.status === "waiting" && (
              <Button disabled={busy} onClick={() => action("advance")}>
                Run next round
              </Button>
            )}
            {["queued", "running", "waiting"].includes(selected.status) && (
              <Button
                variant="outline"
                disabled={busy}
                onClick={() => action("cancel")}
              >
                Cancel campaign
              </Button>
            )}
            {["failed", "cancelled"].includes(selected.status) && (
              <Button disabled={busy} onClick={() => action("retry")}>
                Retry as new attempt
              </Button>
            )}
            {selected.status === "completed" &&
              selected.protocol_version === "shared-final-pair-holdout-v2" && (
                <Button disabled={busy} onClick={() => action("finalize")}>
                  Lock protocol and evaluate final set
                </Button>
              )}
            <Button
              variant="outline"
              onClick={() =>
                window.location.assign(
                  `/api/screening/campaigns/${selected.id}/export`,
                )
              }
            >
              Export evidence ZIP
            </Button>
          </div>
          {selected.status !== "finalized" && (
            <p className="quiet">
              Final outcomes stay hidden until this completed protocol is
              locked. Curves shown during exploration use development
              validation.
            </p>
          )}
          <label className="field">
            Seed and acquisition strategy
            <NativeSelect
              value={traceIndex}
              onChange={(e) => setTraceIndex(Number(e.target.value))}
            >
              {selected.traces.map((t, i) => (
                <NativeSelectOption key={`${t.seed}-${t.strategy}`} value={i}>
                  Seed {t.seed} · {t.strategy}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </label>
          {selected.final_results && (
            <label className="field">
              Evaluation set
              <NativeSelect
                value={view}
                onChange={(e) => setView(e.target.value as typeof view)}
              >
                <NativeSelectOption value="development">
                  Development validation
                </NativeSelectOption>
                <NativeSelectOption value="final">
                  Locked final evaluation
                </NativeSelectOption>
              </NativeSelect>
            </label>
          )}
        </CardContent>
      </Card>
      {latest && (
        <>
          <Card>
            <CardHeader>
              <CardTitle>
                {view === "final"
                  ? "Locked final evaluation"
                  : "Development validation"}
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="evidence-metrics">
                <div>
                  <small>Recall@{selected.configuration.top_k}</small>
                  <strong>{number(latest.recall)}</strong>
                </div>
                <div>
                  <small>Precision@{selected.configuration.top_k}</small>
                  <strong>{number(latest.precision)}</strong>
                </div>
                <div>
                  <small>Reported measurements</small>
                  <strong>{latest.budget}</strong>
                </div>
                <div>
                  <small>Acquired matrices</small>
                  <strong>{latest.acquired_matrices}</strong>
                </div>
              </div>
              <RecoveryCurve
                series={series}
                k={selected.configuration.top_k ?? 10}
              />
              <p className="muted small">
                MAE {number(latest.mae)} PercentGrowth units · mean disagreement{" "}
                {number(latest.mean_disagreement)} · empirical ±1.96 SD coverage{" "}
                {number(latest.descriptive_coverage)}. Ensemble spread is not a
                calibrated confidence interval.
              </p>
              {latest.effective_count === 0 && (
                <p className="notice">
                  No effective matrices in this panel: recall and recovery area
                  are undefined.
                </p>
              )}
              {trace?.stop_reason && (
                <p className="muted small">Stopped: {trace.stop_reason}.</p>
              )}
              {view === "final" && selected.final_results && (
                <>
                  <h3>Paired final results</h3>
                  <p className="muted small">
                    Mean paired recovery-area difference (uncertainty minus
                    random): {number(selected.mean_paired_auc_difference, 4)} ·{" "}
                    {selected.paired_auc_differences?.length ?? 0} defined seed
                    pairs.
                  </p>
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Seed</TableHead>
                        <TableHead>Strategy</TableHead>
                        <TableHead>Recovery area</TableHead>
                        <TableHead>Shared budget range</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {selected.final_results.map((t) => (
                        <TableRow key={`${t.seed}-${t.strategy}`}>
                          <TableCell>{t.seed}</TableCell>
                          <TableCell>{t.strategy}</TableCell>
                          <TableCell>{number(t.normalized_auc)}</TableCell>
                          <TableCell>
                            {t.common_budget_start}–{t.common_budget_end}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Ranked evaluation matrices</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="muted small">
                Lower predicted normalized growth ranks first. The displayed
                dose gives the minimum prediction; growth response and
                single-agent benefit are distinct.
              </p>
              <div className="screening-table">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>NSC pair / cell</TableHead>
                      <TableHead>Predicted growth</TableHead>
                      <TableHead>Doses A / B</TableHead>
                      <TableHead>Mean dose disagreement</TableHead>
                      <TableHead>Observed benefit over single agents</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {(showAll
                      ? latest.ranking
                      : latest.ranking.slice(
                          0,
                          selected.configuration.top_k ?? 10,
                        )
                    ).map((p) => (
                      <TableRow key={p.matrix_id}>
                        <TableCell>
                          {p.pair} / {p.cell}
                          {(p.unseen_drugs.length > 0 || p.unseen_cell) && (
                            <small className="unseen-label">
                              Outside training identities:{" "}
                              {p.unseen_drugs.join(", ")}
                              {p.unseen_cell ? " · cell" : ""}
                            </small>
                          )}
                        </TableCell>
                        <TableCell>{number(p.predicted_growth)}</TableCell>
                        <TableCell>
                          {p.dose_a.toExponential(2)} {p.unit_a} /{" "}
                          {p.dose_b.toExponential(2)} {p.unit_b}
                        </TableCell>
                        <TableCell>{number(p.disagreement)}</TableCell>
                        <TableCell>
                          {p.single_agent_benefit == null
                            ? "Unavailable"
                            : number(p.single_agent_benefit)}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
              <Button variant="outline" onClick={() => setShowAll(!showAll)}>
                {showAll ? "Show top K" : "Show all ranked matrices"}
              </Button>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Acquisition history</CardTitle>
            </CardHeader>
            <CardContent>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Round</TableHead>
                    <TableHead>Matrix selected</TableHead>
                    <TableHead>Cumulative budget</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {trace?.points?.map((p) => (
                    <TableRow key={p.round}>
                      <TableCell>{p.round}</TableCell>
                      <TableCell>
                        {p.selected.map((id) => id.slice(0, 12)).join(", ") ||
                          "Initial measurements"}
                        {p.selected_matrices?.map((m) => (
                          <details key={m.id}>
                            <summary>
                              {m.pair} · {m.cell} · {m.doses.length}{" "}
                              measurements
                            </summary>
                            {m.doses.map((d) => (
                              <p className="muted small" key={d.id}>
                                {d.dose_a.toExponential(2)} {d.unit_a} /{" "}
                                {d.dose_b.toExponential(2)} {d.unit_b}: observed
                                growth {number(d.response)}
                              </p>
                            ))}
                            <p className="muted small">
                              {m.laboratory} · {m.study} · plates {m.plate}
                            </p>
                          </details>
                        ))}
                      </TableCell>
                      <TableCell>{p.budget}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </>
      )}
    </>
  );
}
