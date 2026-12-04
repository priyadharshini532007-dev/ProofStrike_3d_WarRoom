// REQ-MP-004: the dock's file validation matches the backend limits (app/main.py, vision/video.py).
import { describe, expect, it } from "vitest";
import { rejectReason } from "./Dock";

const MB = 1024 * 1024;
describe("rejectReason", () => {
  it("accepts screenshots and videos within the limits", () => {
    expect(rejectReason({ name: "a.png", type: "image/png", size: 2 * MB })).toBeNull();
    expect(rejectReason({ name: "a.jpg", type: "image/jpeg", size: 15 * MB })).toBeNull();
    expect(rejectReason({ name: "a.mp4", type: "video/mp4", size: 80 * MB })).toBeNull();
    expect(rejectReason({ name: "a.mov", type: "video/quicktime", size: 1 })).toBeNull();
  });
  it("rejects other types, empty files and oversized files with the file name", () => {
    expect(rejectReason({ name: "a.gif", type: "image/gif", size: 10 })).toMatch(/a\.gif is not/);
    expect(rejectReason({ name: "e.png", type: "image/png", size: 0 })).toMatch(/empty/);
    expect(rejectReason({ name: "big.png", type: "image/png", size: 15 * MB + 1 })).toMatch(/15 MB/);
    expect(rejectReason({ name: "big.mp4", type: "video/mp4", size: 80 * MB + 1 })).toMatch(/80 MB/);
  });
});
