"use client";
import type { components } from "@tdl/api-client";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useState } from "react";
import {
  NativeSelect,
  NativeSelectOption,
} from "@/components/ui/native-select";
type Summary = components["schemas"]["ScreeningSummary"];
type Configuration = components["schemas"]["CampaignConfig"];

export function ScreeningProtocolForm({
  snapshots,
  snapshotId,
  setSnapshotId,
  busy,
  onCreate,
}: {
  snapshots: Summary[];
  snapshotId: string;
  setSnapshotId: (id: string) => void;
  busy: boolean;
  onCreate: (configuration: Configuration) => Promise<void>;
}) {
  const [mode, setMode] = useState<"automatic" | "step">("automatic");
  const [threshold, setThreshold] = useState(50);
  const [rounds, setRounds] = useState(10);
  const [seeds, setSeeds] = useState(5);
  const [budget, setBudget] = useState(10000);
  const [k, setK] = useState(10);
  const [seed, setSeed] = useState(2026);
  const [maxMolar, setMaxMolar] = useState("");
  const [fractions, setFractions] = useState("0.2,0.4,0.2,0.2");
  const snapshot = snapshots.find((s) => s.id === snapshotId);
  async function create(event: React.FormEvent) {
    event.preventDefault();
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
    await onCreate(configuration);
  }
  return (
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
            {snapshot?.pair_count} pairs · {snapshot?.matrix_count} matrices ·{" "}
            {snapshot?.cells.join(", ")}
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
              ["Effective growth ≤", threshold, setThreshold, -1000, 1000],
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
                A molar limit excludes mass-unit conditions. With no limit, all
                supported measured doses are eligible. Dose eligibility does not
                establish safety.
              </p>
            </div>
          </details>
          <p className="muted small">
            Protocol settings are fixed when the attempt is created. Pairs stay
            disjoint across all four roles.
          </p>
          <Button type="submit" disabled={busy}>
            Create campaign
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
