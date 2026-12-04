// @vitest-environment jsdom
// The upload dock: picking and dropping files, refusals, corner taps, sending one run after another, history, replays.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api";
import { useSession } from "../state/session";
import { useUi } from "../state/ui";
import { mockFetch, tick } from "../test/helpers";
import { Dock } from "./Dock";

const png = (name = "a.png") => new File(["x"], name, { type: "image/png" });
const mp4 = (name = "v.mp4") => new File(["x"], name, { type: "video/mp4" });
const pick = (files: File[]) => fireEvent.change(document.querySelector("input[type=file]")!, { target: { files } });
const RUNS = [{ run_id: "R-20261204-0001", status: "finished", started_at: "2026-12-04T10:00:00Z", finished_at: null, mode: "live", receipt_hash: "ab".repeat(32), error: null },
  { run_id: "R-20261204-0002", status: "error", started_at: null, finished_at: null, mode: "live", receipt_hash: null, error: "x" }];

function setup(props: Partial<Parameters<typeof Dock>[0]> = {}) {
  const p = { onStarted: vi.fn(), onOpenRun: vi.fn(), busy: false, health: "rules v1 · missing keys: GEMINI", needTaps: null, ...props };
  render(<Dock {...p} />);
  return p;
}

beforeEach(() => {
  useUi.setState({ dockOpen: true, local: "IDLE" });
  useSession.setState({ profile: { id: "P-1", name: "me", player_tag: null, created_at: "" } });
  mockFetch({ "/api/runs": { runs: RUNS } });
});

describe("Dock", () => {
  it("refuses bad files, keeps at most ten, removes and hides", async () => {
    setup();
    pick([new File(["x"], "a.gif", { type: "image/gif" })]);
    expect(screen.getByText(/a\.gif is not/)).toBeTruthy();
    expect(useUi.getState().local).toBe("IDLE");
    pick(Array.from({ length: 11 }, (_, i) => png(`f${i}.png`)));
    expect(screen.getByText(/Up to 10 files/)).toBeTruthy();
    expect(screen.getByText(/ANALYSE 10 FILES/)).toBeTruthy();
    for (const b of screen.getAllByTitle("Remove from the list")) fireEvent.click(b);
    expect(useUi.getState().local).toBe("IDLE");
    const zone = document.querySelector(".dropzone")!;
    fireEvent.dragOver(zone);
    fireEvent.dragLeave(zone);
    fireEvent.drop(zone, { dataTransfer: { files: [mp4()] } });
    expect(screen.getByText(/gameplay video/)).toBeTruthy();
    expect(screen.getByText(/samples it and analyses the sharpest frame/)).toBeTruthy();
    const files = document.querySelector(".dock-files")!;
    fireEvent.dragOver(files);
    fireEvent.dragLeave(files);
    fireEvent.drop(files, { dataTransfer: { files: [png()] } });
    expect(screen.getByText(/Files are analysed one after another/)).toBeTruthy();
    fireEvent.click(screen.getByTitle("Hide the upload console"));
    fireEvent.click(await screen.findByText(/▴ UPLOAD BATTLE FOOTAGE/));
    expect(useUi.getState().dockOpen).toBe(true);
  });

  it("asks for a profile before sending", () => {
    useSession.setState({ profile: null, dialog: false });
    setup({ health: null });
    expect(screen.getByText(/Checking the backend/)).toBeTruthy();
    pick([png()]);
    fireEvent.click(screen.getByText("CHOOSE A PROFILE TO ANALYSE"));
    expect(useSession.getState().dialog).toBe(true);
  });

  it("corner taps on a single screenshot, then a run that starts and finishes", async () => {
    const start = vi.spyOn(api, "startRun").mockImplementation(async (_f, _th, taps, onP) => {
      onP?.(40);
      expect(taps).toHaveLength(2);
      return { run_id: "R-20261204-0003", stream: "", source: null };
    });
    vi.spyOn(api, "waitRun").mockResolvedValue({ ...RUNS[0], run_id: "R-20261204-0003" });
    const p = setup({ needTaps: "NeedTwoTap: no grid" });
    pick([png()]);
    expect(screen.getByText(/could not find the grid by itself \(no grid\)/)).toBeTruthy();
    const img = screen.getByAltText(/click its top corner/) as HTMLImageElement;
    Object.defineProperty(img, "naturalWidth", { value: 200 });
    Object.defineProperty(img, "naturalHeight", { value: 100 });
    img.getBoundingClientRect = () => ({ left: 0, top: 0, width: 100, height: 50 } as DOMRect);
    fireEvent.click(img, { clientX: 10, clientY: 10 });
    fireEvent.click(img, { clientX: 20, clientY: 20 });
    fireEvent.click(img, { clientX: 30, clientY: 30 }); // a third tap starts again
    fireEvent.click(img, { clientX: 40, clientY: 40 });
    expect(document.querySelectorAll(".tapdot")).toHaveLength(2);
    fireEvent.click(screen.getByText("Hide corners"));
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "15" } });
    await act(async () => { fireEvent.click(screen.getByText("START ANALYSIS")); await tick(5); });
    expect(start).toHaveBeenCalled();
    expect(p.onStarted).toHaveBeenCalledWith("R-20261204-0003", expect.any(String));
    expect(screen.getByText(/finished/)).toBeTruthy();
    fireEvent.click(screen.getByText("R-20261204-0003"));
    expect(p.onOpenRun).toHaveBeenCalledWith("R-20261204-0003");
    vi.restoreAllMocks();
  });

  it("a video run reports its frame; a failed upload can be retried", async () => {
    let n = 0;
    vi.spyOn(api, "startRun").mockImplementation(async () => {
      n += 1;
      if (n === 2) throw new Error("backend said no");
      return { run_id: `R-20261204-000${n}`, stream: "", source: { frame_index: 12, time_s: n === 1 ? 0.4 : null, frames_sampled: 9 } };
    });
    vi.spyOn(api, "waitRun").mockResolvedValue({ ...RUNS[1] });
    const p = setup();
    pick([mp4(), png("b.png")]);
    await act(async () => { fireEvent.click(screen.getByText("ANALYSE 2 FILES")); await tick(5); });
    expect(p.onStarted).toHaveBeenCalledWith("R-20261204-0001", "");
    expect(screen.getAllByText(/frame 12 \(0\.4 s\)/).length).toBeGreaterThan(0);
    expect(screen.getByText("backend said no")).toBeTruthy();
    fireEvent.click(screen.getAllByText("retry").at(-1)!);
    expect(screen.getByText(/Click the grass area/)).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByText("START ANALYSIS")); await tick(5); });
    vi.restoreAllMocks();
  });

  it("first upload failing returns to the picked state", async () => {
    vi.spyOn(api, "startRun").mockRejectedValue(new Error("down"));
    setup({ busy: true });
    pick([png()]);
    expect(screen.getByText("RUN IN PROGRESS…")).toBeTruthy();
    vi.restoreAllMocks();
  });

  it("history lists runs, refreshes, reports errors; replays can be picked", async () => {
    const onReplay = vi.fn();
    const p = setup({ replays: [{ file: "r1.json", label: "Run 1" }], onReplay });
    fireEvent.click(await screen.findByText(/history \(2\)/));
    fireEvent.click(screen.getByText("R-20261204-0001"));
    expect(p.onOpenRun).toHaveBeenCalled();
    mockFetch({ "/api/runs": { status: 500, body: { detail: "db locked" } } });
    await act(async () => { fireEvent.click(screen.getByText("refresh")); await tick(5); });
    expect(screen.getByText(/db locked/)).toBeTruthy();
    mockFetch({ "/api/runs": { runs: [] } });
    await act(async () => { fireEvent.click(screen.getByText("refresh")); await tick(5); });
    expect(screen.getByText("No runs recorded yet.")).toBeTruthy();
    fireEvent.click(screen.getByText("×"));
    fireEvent.change(document.querySelector(".replaysel")!, { target: { value: "r1.json" } });
    expect(onReplay).toHaveBeenCalledWith("r1.json");
    fireEvent.change(document.querySelector(".replaysel")!, { target: { value: "" } });
  });
  it("live stream: shares the screen, grabs a frame as a PNG upload, stops; refusals are shown", async () => {
    const stop = vi.fn();
    let ended: () => void = () => {};
    const track = { stop, addEventListener: (_: string, f: () => void) => { ended = f; } };
    const stream = { getTracks: () => [track], getVideoTracks: () => [track] };
    const gdm = vi.fn().mockRejectedValueOnce(new Error("Permission denied")).mockResolvedValue(stream);
    Object.defineProperty(navigator, "mediaDevices", { value: { getDisplayMedia: gdm }, configurable: true });
    const play = vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
    const vw = vi.spyOn(HTMLVideoElement.prototype, "videoWidth", "get").mockReturnValueOnce(0).mockReturnValue(640);
    vi.spyOn(HTMLVideoElement.prototype, "videoHeight", "get").mockReturnValue(360);
    const ctx = vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({ drawImage: vi.fn() } as unknown as CanvasRenderingContext2D);
    const blob = vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation(function (cb: BlobCallback) { cb(new Blob(["x"], { type: "image/png" })); });
    setup();
    fireEvent.click(screen.getByText("LIVE: SHARE SCREEN"));
    await act(() => tick(5));
    expect(screen.getByText(/Screen sharing did not start: Permission denied/)).toBeTruthy();
    fireEvent.click(screen.getByText("LIVE: SHARE SCREEN"));
    await act(() => tick(5));
    expect(gdm).toHaveBeenLastCalledWith({ video: true, audio: false });
    fireEvent.click(screen.getByText("GRAB FRAME"));
    expect(screen.getByText(/no frame yet/)).toBeTruthy();
    fireEvent.click(screen.getByText("GRAB FRAME"));
    expect(screen.getByText(/live-frame-.*\.png/)).toBeTruthy();
    fireEvent.click(screen.getByText("STOP SHARING"));
    expect(stop).toHaveBeenCalled();
    fireEvent.click(screen.getByText("LIVE: SHARE SCREEN"));
    await act(() => tick(5));
    act(() => ended());                                  // the browser's own "stop sharing" bar
    expect(screen.getByText("LIVE: SHARE SCREEN")).toBeTruthy();
    for (const m of [play, vw, ctx, blob]) m.mockRestore();
  });
});
