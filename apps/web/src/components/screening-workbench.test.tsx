import { render, screen } from "@testing-library/react";
import { expect, test, vi, afterEach } from "vitest";
import { ScreeningWorkbench } from "./screening-workbench";
afterEach(() => vi.unstubAllGlobals());
test("researcher sees real-data setup instructions instead of a lineage demonstration", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      async () =>
        new Response("[]", { headers: { "Content-Type": "application/json" } }),
    ),
  );
  render(<ScreeningWorkbench />);
  expect(
    await screen.findByText("Import an ALMANAC panel to begin"),
  ).toBeInTheDocument();
  expect(screen.getByText(/tdl almanac-import/)).toBeInTheDocument();
  expect(screen.queryByText("Forecast setup")).not.toBeInTheDocument();
});

test("researcher queues a campaign and cannot finalize a queued attempt", async () => {
  const user = (await import("@testing-library/user-event")).default.setup();
  const id = "a".repeat(64);
  const summary = {
    id,
    name: "Audited ALMANAC panel",
    synthetic: false,
    source_sha256: id,
    source_url: "https://example.org",
    matrix_count: 40,
    pair_count: 20,
    cells: ["MCF7"],
    audit: {},
    limitations: [],
  };
  const records: unknown[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      if (url.pathname.endsWith("/snapshots")) return Response.json([summary]);
      if (request.method === "POST") {
        const configuration = await request.json();
        const record = {
          id: "b".repeat(32),
          configuration,
          status: "queued",
          created_at: "2026-11-02",
          traces: [],
          final_results: null,
          error: null,
          method_version: "identity-random-forest-v1",
          software_version: "0.2.0",
        };
        records.push(record);
        return Response.json(record, { status: 201 });
      }
      return Response.json(records);
    }),
  );
  render(<ScreeningWorkbench />);
  await screen.findByText(/Audited ALMANAC panel/);
  await user.click(screen.getByRole("button", { name: "Create campaign" }));
  expect(
    await screen.findByText("queued", { exact: true }),
  ).toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: /Lock protocol/ }),
  ).not.toBeInTheDocument();
});
