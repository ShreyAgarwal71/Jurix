import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { ApiError, apiRequest } from "../src/lib/api";
import { clearLastFailure, getLastFailure, recordFailure } from "../src/lib/failure-context";

beforeEach(() => { clearLastFailure(); sessionStorage.clear(); });
afterEach(() => { clearLastFailure(); sessionStorage.clear(); vi.unstubAllGlobals(); vi.useRealTimers(); vi.restoreAllMocks(); });

it("preserves server retry decisions, references and existing rules", async () => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date("2026-11-16T12:00:00Z"));
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ok:false, status:503, json:async () => ({
    error:{code:"sample_failure", message:"Sample failed. Change the input.",retryable:false,
      rules:["rule_one",42]}, request_id:"req-test",
  })}));
  await expect(apiRequest("/sample", "PRIVATE_TOKEN", {body:"PRIVATE_BODY"})).rejects.toMatchObject({
    status:503,code:"sample_failure",retryable:false,requestId:"req-test",rules:["rule_one"],
  });
  expect(getLastFailure()).toEqual({code:"sample_failure",request_id:"req-test",occurred_at:"2026-11-16T12:00:00.000Z"});
});

it("records an unreachable server without inventing a server reference", async () => {
  vi.stubGlobal("fetch",vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
  await expect(apiRequest("/sample")).rejects.toMatchObject({
    status:0,code:"network_error",retryable:true,requestId:null,
    message:"Jurix could not be reached. Check your connection and try again.",
  });
  expect(getLastFailure()).toMatchObject({code:"network_error",request_id:null});
});

it("does not record cancellation as a network failure", async () => {
  recordFailure("previous","req-previous");
  const before=getLastFailure();
  const controller=new AbortController();
  controller.abort();
  const error=new DOMException("Cancelled","AbortError");
  vi.stubGlobal("fetch",vi.fn().mockRejectedValue(error));
  await expect(apiRequest("/sample",null,{signal:controller.signal})).rejects.toBe(error);
  expect(getLastFailure()).toEqual(before);
});

it("keeps the last failure after a successful request", async () => {
  recordFailure("previous","req-previous");
  const before=getLastFailure();
  vi.stubGlobal("fetch",vi.fn().mockResolvedValue({ok:true,json:async () => ({saved:true})}));
  expect(await apiRequest("/sample")).toEqual({saved:true});
  expect(getLastFailure()).toEqual(before);
});

it("returns a copy and can clear diagnostics", () => {
  recordFailure("sample","req-test");
  const copy=getLastFailure()!;
  copy.code="changed";
  expect(getLastFailure()?.code).toBe("sample");
  clearLastFailure();
  expect(getLastFailure()).toBeNull();
});

it("records unavailable metadata honestly for non-JSON HTTP failures", async () => {
  vi.stubGlobal("fetch",vi.fn().mockResolvedValue({ok:false,status:502,json:async () => {throw new SyntaxError();}}));
  await expect(apiRequest("/sample")).rejects.toMatchObject({status:502,retryable:true,requestId:null});
  expect(getLastFailure()).toMatchObject({code:null,request_id:null});
});

it("keeps old ApiError constructor calls compatible", () => {
  const error=new ApiError("Old caller",403,"blocked",["rule"]);
  expect(error).toMatchObject({message:"Old caller",status:403,code:"blocked",rules:["rule"],retryable:false,requestId:null});
});

it("keeps the last failure across a reload in the same tab", async () => {
  recordFailure("document_not_found","req-1");
  vi.resetModules();
  const fresh=await import("../src/lib/failure-context");
  expect(fresh.getLastFailure()).toMatchObject({code:"document_not_found",request_id:"req-1"});
});

it("clears the stored failure as well", async () => {
  recordFailure("document_not_found","req-1");
  clearLastFailure();
  expect(sessionStorage.getItem("jurix:last-failure")).toBeNull();
  vi.resetModules();
  const fresh=await import("../src/lib/failure-context");
  expect(fresh.getLastFailure()).toBeNull();
});

it.each([
  "not json",
  JSON.stringify(null),
  JSON.stringify({code:1,request_id:null,occurred_at:"2026-12-03T17:06:12.345Z"}),
  JSON.stringify({code:null,request_id:null}),
])("ignores and removes a stored value %j", (stored) => {
  sessionStorage.setItem("jurix:last-failure",stored);
  expect(getLastFailure()).toBeNull();
  expect(sessionStorage.getItem("jurix:last-failure")).toBeNull();
});

it("keeps the failure for this page load when storage is switched off", () => {
  vi.spyOn(Storage.prototype,"setItem").mockImplementation(() => {throw new Error("Storage disabled");});
  recordFailure("document_not_found","req-1");
  expect(getLastFailure()).toMatchObject({code:"document_not_found",request_id:"req-1"});
});
