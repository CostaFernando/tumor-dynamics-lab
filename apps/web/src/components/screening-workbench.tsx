"use client";
import type { components } from "@tdl/api-client";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useCallback, useEffect, useState } from "react";
import { runApi, apiError } from "@/lib/run-api";
import { ScreeningProtocolForm } from "./screening-protocol-form";
import { ScreeningEvidence } from "./screening-evidence";
type Summary = components["schemas"]["ScreeningSummary"];
type Campaign = components["schemas"]["CampaignRecord"];
type Configuration = components["schemas"]["CampaignConfig"];
type Action = "advance" | "cancel" | "retry" | "finalize";
export function ScreeningWorkbench() {
  const [snapshots, setSnapshots] = useState<Summary[] | null>(null);
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [snapshotId, setSnapshotId] = useState("");
  const [selectedId, setSelectedId] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [traceIndex, setTraceIndex] = useState(0);
  const [view, setView] = useState<"development" | "final">("development");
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
  async function create(configuration: Configuration) {
    setBusy(true);
    setError("");
    try {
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
            <ScreeningProtocolForm
              snapshots={snapshots}
              snapshotId={snapshotId}
              setSnapshotId={setSnapshotId}
              busy={busy}
              onCreate={create}
            />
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
                <ScreeningEvidence
                  selected={selected}
                  busy={busy}
                  action={action}
                  traceIndex={traceIndex}
                  setTraceIndex={setTraceIndex}
                  view={view}
                  setView={setView}
                />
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
