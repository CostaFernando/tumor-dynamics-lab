"use client";
import { useCallback, useEffect, useState } from "react";
import type { components } from "@tdl/api-client";
import { runApi, apiError } from "@/lib/run-api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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
type Summary = components["schemas"]["ScreeningSummary"];
type Campaign = components["schemas"]["CampaignRecord"];
type Configuration = components["schemas"]["CampaignConfig"];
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

export function ScreeningWorkbench() {
  const [snapshots, setSnapshots] = useState<Summary[] | null>(null);
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [snapshotId, setSnapshotId] = useState("");
  const [selectedId, setSelectedId] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [mode, setMode] = useState<"automatic" | "step">("automatic");
  const [threshold, setThreshold] = useState(50);
  const [rounds, setRounds] = useState(10);
  const [seeds, setSeeds] = useState(5);
  const [budget, setBudget] = useState(10000);
  const [k, setK] = useState(10);
  const [seed, setSeed] = useState(2026);
  const [maxMolar, setMaxMolar] = useState("");
  const [fractions, setFractions] = useState("0.2,0.4,0.2,0.2");
  const [traceIndex, setTraceIndex] = useState(0);
  const [view, setView] = useState<"development" | "final">("development");
  const [showAll, setShowAll] = useState(false);
  const refresh = useCallback(async () => {
    const response = await runApi().GET("/screening/campaigns");
    if (!response.data) throw new Error("The API could not load campaigns.");
    setCampaigns(response.data ?? []);
    setSelectedId((previous) => previous || response.data?.[0]?.id || "");
  }, []);
  useEffect(() => {
    let active = true;
    Promise.all([
      runApi().GET("/screening/snapshots"),
      runApi().GET("/screening/campaigns"),
    ])
      .then(([s, c]) => {
        if (!s.data || !c.data)
          throw new Error("The API could not load the screening workspace.");
        if (active) {
          setSnapshots(s.data ?? []);
          setSnapshotId(s.data?.[0]?.id ?? "");
          setCampaigns(c.data ?? []);
          setSelectedId(c.data?.[0]?.id ?? "");
        }
      })
      .catch((e) => {
        if (active) setError(String(e));
      });
    return () => {
      active = false;
    };
  }, []);
  const active = campaigns.some(
    (c) => c.status === "queued" || c.status === "running",
  );
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(() => {
      refresh().catch((e) => setError(String(e)));
    }, 1500);
    return () => clearInterval(timer);
  }, [active, refresh]);
  const selected = campaigns.find((c) => c.id === selectedId);
  const snapshot = snapshots?.find((s) => s.id === snapshotId);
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

  async function create(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const configuration: Configuration = {
        snapshot_id: snapshotId,
        mode,
        rounds,
        seeds,
        seed,
        efficacy_threshold: threshold,
        top_k: k,
        max_measurements: budget,
        max_molar: maxMolar ? Number(maxMolar) : null,
        fractions: fractions.split(",").map(Number),
      };
      const response = await runApi().POST("/screening/campaigns", {
        body: configuration,
      });
      if (response.error) throw new Error(apiError(response.error));
      await refresh();
      setSelectedId(response.data!.id);
      setTraceIndex(0);
      setView("development");
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  async function action(action: Action) {
    if (!selected) return;
    setBusy(true);
    setError("");
    try {
      const response = await runApi().POST(
        "/screening/campaigns/{identity}/{action}",
        { params: { path: { identity: selected.id, action } } },
      );
      if (response.error) throw new Error(apiError(response.error));
      await refresh();
      setSelectedId(response.data!.id);
      if (action === "finalize") setView("final");
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  if (snapshots === null)
    return (
      <main className="empty-workspace">
        {error ? (
          <>
            <h1>Unable to open the screening workspace</h1>
            <p role="alert">{error}</p>
            <Button onClick={() => location.reload()}>Try again</Button>
          </>
        ) : (
          <p role="status">Loading screening workspace…</p>
        )}
      </main>
    );
  if (!snapshots.length)
    return (
      <main className="empty-workspace">
        <p className="eyebrow">Tumor Dynamics Lab</p>
        <h1>Import an ALMANAC panel to begin</h1>
        <p>
          Prepare an audited screening snapshot through the CLI, then reload
          this workspace.
        </p>
        <code>
          uv run tdl almanac-import /path/to/ComboDrugGrowth_Nov2017.zip --cell
          MCF7
        </code>
        <p>
          For a fictional software demonstration, run <code>pnpm demo</code>.
          Synthetic results do not establish biological validity.
        </p>
        <Button onClick={() => location.reload()}>Reload workspace</Button>
      </main>
    );
  return (
    <>
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark">∿</span>Tumor Dynamics Lab
        </div>
        <span className="badge">Local combination screening</span>
      </header>
      <main className="workbench">
        <div className="workspace-heading">
          <div>
            <p className="eyebrow">Retrospective experimental selection</p>
            <h1>Which experiment should come next?</h1>
            <p className="muted">
              Predict functional response, acquire measured dose matrices and
              compare learning under a declared budget.
            </p>
          </div>
          <span className="badge">
            {snapshot?.synthetic ? "FICTIONAL DEMO" : "ALMANAC PILOT"}
          </span>
        </div>
        {error && (
          <p className="notice" role="alert">
            {error}
          </p>
        )}
        <div className="screening-grid">
          <aside className="stack">
            <Card>
              <CardHeader>
                <CardTitle>Panel and protocol</CardTitle>
              </CardHeader>
              <CardContent>
                <form className="stack" onSubmit={create}>
                  <label className="field">
                    Screening snapshot
                    <NativeSelect
                      value={snapshotId}
                      onChange={(e) => setSnapshotId(e.target.value)}
                    >
                      {snapshots.map((s) => (
                        <NativeSelectOption key={s.id} value={s.id}>
                          {s.name} · {s.id.slice(0, 8)}
                        </NativeSelectOption>
                      ))}
                    </NativeSelect>
                  </label>
                  <p className="muted small">
                    {snapshot?.pair_count} pairs · {snapshot?.matrix_count}{" "}
                    matrices · {snapshot?.cells.join(", ")}
                  </p>
                  <label className="field">
                    Execution
                    <NativeSelect
                      value={mode}
                      onChange={(e) => setMode(e.target.value as typeof mode)}
                    >
                      <NativeSelectOption value="automatic">
                        Automatic rounds
                      </NativeSelectOption>
                      <NativeSelectOption value="step">
                        One round at a time
                      </NativeSelectOption>
                    </NativeSelect>
                  </label>
                  {(
                    [
                      [
                        "Effective growth ≤",
                        threshold,
                        setThreshold,
                        -1000,
                        1000,
                      ],
                      ["Acquisition rounds", rounds, setRounds, 1, 100],
                      ["Paired seeds", seeds, setSeeds, 1, 10],
                      ["Recall top K", k, setK, 1, 1000],
                      ["Measurement budget", budget, setBudget, 1, 1000000],
                    ] as const
                  ).map(([label, value, set, min, max]) => (
                    <label className="field" key={label}>
                      {label}
                      <input
                        required
                        type="number"
                        min={min}
                        max={max}
                        step={label === "Effective growth ≤" ? "any" : 1}
                        value={value}
                        onChange={(e) => set(Number(e.target.value))}
                      />
                    </label>
                  ))}
                  <details>
                    <summary>Reproducible protocol settings</summary>
                    <div className="stack">
                      <label className="field">
                        Base random seed
                        <input
                          type="number"
                          min="0"
                          max="1073741824"
                          value={seed}
                          onChange={(e) => setSeed(Number(e.target.value))}
                        />
                      </label>
                      <label className="field">
                        Initial, acquisition, validation, final fractions
                        <input
                          required
                          value={fractions}
                          onChange={(e) => setFractions(e.target.value)}
                        />
                      </label>
                      <label className="field">
                        Maximum molar dose (optional)
                        <input
                          type="number"
                          step="any"
                          min="0"
                          value={maxMolar}
                          onChange={(e) => setMaxMolar(e.target.value)}
                        />
                      </label>
                      <p className="muted small">
                        A molar limit excludes mass-unit conditions. With no
                        limit, all supported measured doses are eligible. Dose
                        eligibility does not establish safety.
                      </p>
                    </div>
                  </details>
                  <p className="muted small">
                    Protocol settings are fixed when the attempt is created.
                    Pairs stay disjoint across all four roles.
                  </p>
                  <Button type="submit" disabled={busy}>
                    Create campaign
                  </Button>
                </form>
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Source audit</CardTitle>
              </CardHeader>
              <CardContent>
                <p className="snapshot-id">SHA-256 {snapshot?.source_sha256}</p>
                <p className="muted small">
                  {snapshot?.synthetic
                    ? "Fictional observations exercise software behavior."
                    : "NCI-ALMANAC · source-normalized growth with a time-zero reference."}
                </p>
                <details>
                  <summary>Coverage and limitations</summary>
                  <dl>
                    {Object.entries(snapshot?.audit ?? {}).map(
                      ([key, value]) => (
                        <div key={key}>
                          {key.replaceAll("_", " ")}: {value}
                        </div>
                      ),
                    )}
                  </dl>
                  {snapshot?.limitations.map((text) => (
                    <p className="muted small" key={text}>
                      {text}
                    </p>
                  ))}
                </details>
              </CardContent>
            </Card>
          </aside>
          <section className="stack">
            {!selected ? (
              <Card>
                <CardContent>
                  <h2>Create your first campaign</h2>
                  <p>
                    The separate worker processes campaigns after creation.
                    Start it with <code>pnpm worker</code>.
                  </p>
                </CardContent>
              </Card>
            ) : (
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
                      Snapshot {selected.configuration.snapshot_id.slice(0, 12)}{" "}
                      · {selected.method_version}. Editing the draft does not
                      change this attempt.
                    </p>
                    {selected.error && <p role="alert">{selected.error}</p>}
                    <div className="row campaign-actions">
                      {selected.status === "waiting" && (
                        <Button
                          disabled={busy}
                          onClick={() => action("advance")}
                        >
                          Run next round
                        </Button>
                      )}
                      {["queued", "running", "waiting"].includes(
                        selected.status,
                      ) && (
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
                      {selected.status === "completed" && (
                        <Button
                          disabled={busy}
                          onClick={() => action("finalize")}
                        >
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
                        Final outcomes stay hidden until this completed protocol
                        is locked. Curves shown during exploration use
                        development validation.
                      </p>
                    )}
                    <label className="field">
                      Seed and acquisition strategy
                      <NativeSelect
                        value={traceIndex}
                        onChange={(e) => setTraceIndex(Number(e.target.value))}
                      >
                        {selected.traces.map((t, i) => (
                          <NativeSelectOption
                            key={`${t.seed}-${t.strategy}`}
                            value={i}
                          >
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
                          onChange={(e) =>
                            setView(e.target.value as typeof view)
                          }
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
                            <small>
                              Precision@{selected.configuration.top_k}
                            </small>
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
                          MAE {number(latest.mae)} PercentGrowth units · mean
                          disagreement {number(latest.mean_disagreement)} ·
                          empirical ±1.96 SD coverage{" "}
                          {number(latest.descriptive_coverage)}. Ensemble spread
                          is not a calibrated confidence interval.
                        </p>
                        {latest.effective_count === 0 && (
                          <p className="notice">
                            No effective matrices in this panel: recall and
                            recovery area are undefined.
                          </p>
                        )}
                        {trace?.stop_reason && (
                          <p className="muted small">
                            Stopped: {trace.stop_reason}.
                          </p>
                        )}
                        {view === "final" && selected.final_results && (
                          <>
                            <h3>Paired final results</h3>
                            <p className="muted small">
                              Mean paired recovery-area difference (uncertainty
                              minus random):{" "}
                              {number(selected.mean_paired_auc_difference, 4)} ·{" "}
                              {selected.paired_auc_differences?.length ?? 0}{" "}
                              defined seed pairs.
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
                                    <TableCell>
                                      {number(t.normalized_auc)}
                                    </TableCell>
                                    <TableCell>
                                      {t.common_budget_start}–
                                      {t.common_budget_end}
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
                          Lower predicted normalized growth ranks first. The
                          displayed dose gives the minimum prediction; growth
                          response and single-agent benefit are distinct.
                        </p>
                        <div className="screening-table">
                          <Table>
                            <TableHeader>
                              <TableRow>
                                <TableHead>NSC pair / cell</TableHead>
                                <TableHead>Predicted growth</TableHead>
                                <TableHead>Doses A / B</TableHead>
                                <TableHead>Mean dose disagreement</TableHead>
                                <TableHead>
                                  Observed benefit over single agents
                                </TableHead>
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
                                    {(p.unseen_drugs.length > 0 ||
                                      p.unseen_cell) && (
                                      <small className="unseen-label">
                                        Outside training identities:{" "}
                                        {p.unseen_drugs.join(", ")}
                                        {p.unseen_cell ? " · cell" : ""}
                                      </small>
                                    )}
                                  </TableCell>
                                  <TableCell>
                                    {number(p.predicted_growth)}
                                  </TableCell>
                                  <TableCell>
                                    {p.dose_a.toExponential(2)} {p.unit_a} /{" "}
                                    {p.dose_b.toExponential(2)} {p.unit_b}
                                  </TableCell>
                                  <TableCell>
                                    {number(p.disagreement)}
                                  </TableCell>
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
                        <Button
                          variant="outline"
                          onClick={() => setShowAll(!showAll)}
                        >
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
                                  {p.selected
                                    .map((id) => id.slice(0, 12))
                                    .join(", ") || "Initial measurements"}
                                  {p.selected_matrices?.map((m) => (
                                    <details key={m.id}>
                                      <summary>
                                        {m.pair} · {m.cell} · {m.doses.length}{" "}
                                        measurements
                                      </summary>
                                      {m.doses.map((d) => (
                                        <p className="muted small" key={d.id}>
                                          {d.dose_a.toExponential(2)} {d.unit_a}{" "}
                                          / {d.dose_b.toExponential(2)}{" "}
                                          {d.unit_b}: observed growth{" "}
                                          {number(d.response)}
                                        </p>
                                      ))}
                                      <p className="muted small">
                                        {m.laboratory} · {m.study} · plates{" "}
                                        {m.plate}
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
            )}
          </section>
          <aside className="stack">
            <Card>
              <CardHeader>
                <CardTitle>Campaign history</CardTitle>
              </CardHeader>
              <CardContent className="stack">
                {campaigns.length ? (
                  campaigns.map((c) => (
                    <Button
                      key={c.id}
                      variant={c.id === selectedId ? "secondary" : "outline"}
                      className="history-entry"
                      onClick={() => {
                        setSelectedId(c.id);
                        setTraceIndex(0);
                        setView("development");
                      }}
                    >
                      {c.id.slice(0, 10)}
                      <small>
                        {c.status} · {c.created_at.slice(0, 10)}
                      </small>
                    </Button>
                  ))
                ) : (
                  <p>No campaigns yet.</p>
                )}
              </CardContent>
            </Card>
            <p className="notice">
              Research use. PercentGrowth is normalized growth, not percent cell
              death. Retrospective efficiency does not establish clinical
              benefit.
            </p>
          </aside>
        </div>
      </main>
    </>
  );
}
