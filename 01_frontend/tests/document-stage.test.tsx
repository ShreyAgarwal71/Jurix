import { act, useState } from "react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { DocumentStageView } from "../src/app/documents/document-stage";
import type { DocumentStage, DocumentSummary } from "../src/lib/documents";

const mocks = vi.hoisted(() => ({getToken: vi.fn(async () => "token"), getDocument: vi.fn(), explain: vi.fn(), classify: vi.fn()}));
vi.mock("@clerk/nextjs", () => ({useAuth: () => ({getToken:mocks.getToken, isSignedIn:true})}));
vi.mock("../src/lib/documents", async original => ({
  ...await original<typeof import("../src/lib/documents")>(),
  getDocument:mocks.getDocument, startExplanations:mocks.explain, startClassification:mocks.classify,
}));
const stage: DocumentStage = {name:"ready",job_id:null,completed:null,total:null,clause_count:3,
  explained_count:0,labelled_count:0,flagged_count:0,error:null,retry_action:null};
const doc: DocumentSummary = {document_id:"doc",title:"Lease",kind:"paste",format:"text",file_name:null,
  size_bytes:null,character_count:30,status:"ready",created_at:"2026-11-30T00:00:00Z",updated_at:"2026-11-30T00:00:00Z",clause_count:3,disclaimer:"",stage};
function Harness({initial}: {initial: DocumentSummary}) {
  const [document,setDocument] = useState(initial);
  return <DocumentStageView document={document} onChanged={setDocument}/>;
}
beforeEach(() => {vi.resetAllMocks(); mocks.getToken.mockResolvedValue("token");});
afterEach(() => {cleanup(); vi.useRealTimers();});
it("shows Ready and persisted counts without polling", async () => {
  vi.useFakeTimers();
  render(<Harness initial={doc}/>);
  expect(screen.getByRole("status").textContent).toBe("Ready");
  expect(screen.getByText("3 clauses · none explained · 0 labelled · 0 flagged")).toBeTruthy();
  await act(async () => {await vi.advanceTimersByTimeAsync(6000);});
  expect(mocks.getDocument).not.toHaveBeenCalled();
});
it("polls an active stage and stops when the refreshed document is Ready", async () => {
  vi.useFakeTimers();
  mocks.getDocument.mockResolvedValue({...doc,stage:{...stage,explained_count:3}});
  render(<Harness initial={{...doc,stage:{...stage,name:"explaining",job_id:"job",completed:1,total:3}}}/>);
  expect(screen.getByText("Explaining clauses (1 of 3)")).toBeTruthy();
  await act(async () => {await vi.advanceTimersByTimeAsync(2000);});
  expect(screen.getByRole("status").textContent).toBe("Ready");
  await act(async () => {await vi.advanceTimersByTimeAsync(6000);});
  expect(mocks.getDocument).toHaveBeenCalledTimes(1);
});
it("resumes the failed classification with its saved jurisdiction", async () => {
  const failed = {...doc,stage:{...stage,name:"failed" as const,retry_action:"classify" as const,
    error:{code:"clause_law_lookup_failed",message:"Law lookup failed. Try again.",retryable:true}}};
  mocks.getDocument.mockResolvedValueOnce({...failed, classification_progress:{jurisdiction:"US-FED"}})
    .mockResolvedValueOnce({...doc,stage:{...stage,name:"labelling",job_id:"new",completed:3,total:3}});
  mocks.classify.mockResolvedValue({});
  render(<Harness initial={failed}/>);
  fireEvent.click(screen.getByRole("button",{name:"Try again"}));
  await act(async () => {});
  expect(mocks.classify).toHaveBeenCalledWith("token","doc","US-FED");
  expect(mocks.explain).not.toHaveBeenCalled();
  expect(screen.getByText("Labelling clauses (3 of 3)")).toBeTruthy();
});
it("resumes explanation failures through the explanation endpoint", async () => {
  mocks.getDocument.mockResolvedValue(doc);
  mocks.explain.mockResolvedValue({});
  render(<Harness initial={{...doc,stage:{...stage,name:"failed",retry_action:"explain",
    error:{code:"job_interrupted",message:"Stopped. Try again.",retryable:true}}}}/>);
  fireEvent.click(screen.getByRole("button",{name:"Try again"}));
  await act(async () => {});
  expect(mocks.explain).toHaveBeenCalledWith("token","doc");
  expect(mocks.classify).not.toHaveBeenCalled();
});
it("does not offer automatic retry for a nonretryable failure", () => {
  render(<Harness initial={{...doc,stage:{...stage,name:"failed",retry_action:"explain",
    error:{code:"internal_error",message:"Report this failure.",retryable:false}}}}/>);
  expect(screen.getByText("Failed: Report this failure.")).toBeTruthy();
  expect(screen.queryByRole("button",{name:"Try again"})).toBeNull();
});

it("retries checking after a failed progress check without restarting the job", async () => {
  const {ApiError} = await import("../src/lib/api");
  vi.useFakeTimers();
  mocks.getDocument.mockRejectedValueOnce(new ApiError("Connection lost. Try again.",0,"network_error",[],{retryable:true}))
    .mockResolvedValueOnce(doc);
  render(<Harness initial={{...doc,stage:{...stage,name:"explaining",job_id:"job",completed:1,total:3}}}/>);
  await act(async () => {await vi.advanceTimersByTimeAsync(2000);});
  expect(screen.getByRole("alert").textContent).toBe("Connection lost. Try again.");
  fireEvent.click(screen.getByRole("button",{name:"Try again"}));
  await act(async () => {await vi.advanceTimersByTimeAsync(2000);});
  expect(screen.getByRole("status").textContent).toBe("Ready");
  expect(mocks.getDocument).toHaveBeenCalledTimes(2);
  expect(mocks.explain).not.toHaveBeenCalled();
  expect(mocks.classify).not.toHaveBeenCalled();
});

it("keeps polling after a non-retryable failed poll and clears the notice once a poll succeeds", async () => {
  const {ApiError} = await import("../src/lib/api");
  vi.useFakeTimers();
  mocks.getDocument.mockRejectedValueOnce(new ApiError("Progress could not be read.",500,"internal_error",[],{retryable:false}))
    .mockResolvedValueOnce(doc);
  render(<Harness initial={{...doc,stage:{...stage,name:"explaining",job_id:"job",completed:3,total:3}}}/>);
  await act(async () => {await vi.advanceTimersByTimeAsync(2000);});
  expect(screen.getByRole("alert").textContent).toBe("Progress could not be read.");
  await act(async () => {await vi.advanceTimersByTimeAsync(2000);});
  expect(screen.getByRole("status").textContent).toBe("Ready");
  expect(screen.queryByRole("alert")).toBeNull();
  expect(mocks.getDocument).toHaveBeenCalledTimes(2);
});

it("says clause in the singular for a document of one clause", () => {
  render(<Harness initial={{...doc,stage:{...stage,clause_count:1}}}/>);
  expect(screen.getByText("1 clause · none explained · 0 labelled · 0 flagged")).toBeTruthy();
});

it("offers Continue explaining when an explanation was not kept as advice", async () => {
  const resumed = {...doc,stage:{...stage,name:"explaining" as const,job_id:"new",completed:0,total:3}};
  mocks.getDocument.mockResolvedValue(resumed);
  mocks.explain.mockResolvedValue({});
  render(<Harness initial={{...doc,stage:{...stage,name:"failed",retry_action:"explain",
    error:{code:"explanation_check_failed",message:"An explanation read as advice and was not kept. Continue explaining to try the remaining clauses.",
      retryable:false}}}}/>);
  expect(screen.queryByRole("button",{name:"Try again"})).toBeNull();
  fireEvent.click(screen.getByRole("button",{name:"Continue explaining"}));
  await act(async () => {});
  expect(mocks.explain).toHaveBeenCalledTimes(1);
  expect(mocks.explain).toHaveBeenCalledWith("token","doc");
  expect(mocks.classify).not.toHaveBeenCalled();
  expect(screen.getByText("Explaining clauses (0 of 3)")).toBeTruthy();
});

it("offers no button for another nonretryable failure", () => {
  render(<Harness initial={{...doc,stage:{...stage,name:"failed",retry_action:"explain",
    error:{code:"internal_error",message:"Report this failure.",retryable:false}}}}/>);
  expect(screen.queryByRole("button")).toBeNull();
});
