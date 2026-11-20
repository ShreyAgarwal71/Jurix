import { afterEach, expect, it, vi } from "vitest";
import { apiRequest } from "../src/lib/api";

afterEach(() => vi.unstubAllGlobals());

it("sends JSON with authentication and returns the parsed body", async () => {
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ saved: true }) });
  vi.stubGlobal("fetch", fetchMock);
  const result = await apiRequest("/documents", "token", { method: "POST", body: JSON.stringify({ text: "Terms" }) });
  const headers = fetchMock.mock.calls[0][1].headers as Headers;
  expect(headers.get("Content-Type")).toBe("application/json");
  expect(headers.get("Authorization")).toBe("Bearer token");
  expect(result).toEqual({ saved: true });
});

it("lets the browser choose the multipart boundary and preserves other headers", async () => {
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({}) });
  vi.stubGlobal("fetch", fetchMock);
  const form = new FormData();
  form.append("file", new File(["Terms"], "lease.txt"));
  await apiRequest("/documents", "token", { method: "POST", body: form, headers: { "Content-Type": "application/json", "X-Test": "kept" } });
  const options = fetchMock.mock.calls[0][1];
  expect(options.body).toBe(form);
  expect(options.headers.has("Content-Type")).toBe(false);
  expect(options.headers.get("X-Test")).toBe("kept");
  expect(options.headers.get("Authorization")).toBe("Bearer token");
});

it("preserves structured API errors", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 413, json: async () => ({ error: { code: "file_too_large", message: "Too large" } }) }));
  await expect(apiRequest("/documents")).rejects.toMatchObject({ status: 413, code: "file_too_large", message: "Too large" });
});

it("handles non-JSON failure responses", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 502, json: async () => { throw new SyntaxError(); } }));
  await expect(apiRequest("/documents")).rejects.toMatchObject({ status: 502, message: "The request could not be completed. Try again." });
});
