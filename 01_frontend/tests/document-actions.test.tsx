import { act } from "react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { DocumentActions } from "../src/app/documents/document-actions";
import { ApiError } from "../src/lib/api";
import type { DocumentSummary } from "../src/lib/documents";

const mocks = vi.hoisted(() => ({token:vi.fn(async () => "token"),rename:vi.fn(),remove:vi.fn()}));
vi.mock("@clerk/nextjs", () => ({useAuth: () => ({getToken:mocks.token})}));
vi.mock("../src/lib/documents", async original => ({
  ...await original<typeof import("../src/lib/documents")>(),
  renameDocument:mocks.rename, deleteDocument:mocks.remove,
}));
const doc: DocumentSummary = {document_id:"doc",title:"Lease",kind:"paste",format:"text",file_name:null,
  size_bytes:null,character_count:30,status:"ready",created_at:"2026-11-30T00:00:00Z",updated_at:"2026-11-30T00:00:00Z",clause_count:3,disclaimer:""};
const renamed = vi.fn();
const deleted = vi.fn();
function show(document = doc) {
  return render(<DocumentActions document={document} onRenamed={renamed} onDeleted={deleted}/>);
}
beforeEach(() => {
  vi.resetAllMocks(); mocks.token.mockResolvedValue("token");
  HTMLDialogElement.prototype.showModal = function () {this.setAttribute("open", "");};
  HTMLDialogElement.prototype.close = function () {this.removeAttribute("open");};
});
afterEach(cleanup);
it("trims a title and applies the returned document", async () => {
  mocks.rename.mockResolvedValue({...doc,title:"Updated lease"});
  show();
  fireEvent.click(screen.getByRole("button",{name:"Rename Lease"}));
  fireEvent.change(screen.getByLabelText("Title"),{target:{value:"  Updated lease  "}});
  fireEvent.click(screen.getByRole("button",{name:"Save title"}));
  await act(async () => {});
  expect(mocks.rename).toHaveBeenCalledWith("token","doc","Updated lease");
  expect(renamed).toHaveBeenCalledWith({...doc,title:"Updated lease"});
  expect(screen.queryByLabelText("Title")).toBeNull();
});
it.each([["   ","Title is required."],["😀".repeat(121),"Title must be at most 120 characters."]])("rejects invalid title %s", (title,message) => {
  show(); fireEvent.click(screen.getByRole("button",{name:"Rename Lease"}));
  fireEvent.change(screen.getByLabelText("Title"),{target:{value:title}});
  fireEvent.click(screen.getByRole("button",{name:"Save title"}));
  expect(screen.getByRole("alert").textContent).toBe(message);
  expect(mocks.rename).not.toHaveBeenCalled();
});
it("keeps the title after a retryable failure and retries it", async () => {
  mocks.rename.mockRejectedValueOnce(new ApiError("Unavailable. Try again.",503,"database_unavailable",[],{retryable:true}))
    .mockResolvedValueOnce({...doc,title:"Keep my title"});
  show(); fireEvent.click(screen.getByRole("button",{name:"Rename Lease"}));
  fireEvent.change(screen.getByLabelText("Title"),{target:{value:"Keep my title"}});
  fireEvent.click(screen.getByRole("button",{name:"Save title"}));
  await screen.findByRole("alert");
  expect((screen.getByLabelText("Title") as HTMLInputElement).value).toBe("Keep my title");
  fireEvent.click(screen.getByRole("button",{name:"Try again"}));
  await act(async () => {});
  expect(mocks.rename).toHaveBeenCalledTimes(2);
  expect(mocks.rename.mock.calls[1]).toEqual(mocks.rename.mock.calls[0]);
});
it("cancels rename without saving", () => {
  show(); fireEvent.click(screen.getByRole("button",{name:"Rename Lease"}));
  fireEvent.click(screen.getByRole("button",{name:"Cancel"}));
  expect(mocks.rename).not.toHaveBeenCalled();
  expect(screen.queryByLabelText("Title")).toBeNull();
});
it("names the document in its confirmation and deletes only after confirmation", async () => {
  show(); fireEvent.click(screen.getByRole("button",{name:"Delete Lease"}));
  expect(screen.getByRole("dialog",{name:"Delete “Lease”?"})).toBeTruthy();
  expect(mocks.remove).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button",{name:"Delete document"}));
  await act(async () => {});
  expect(mocks.remove).toHaveBeenCalledWith("token","doc");
  expect(deleted).toHaveBeenCalledWith("doc");
});
it("cancels delete without removing anything", () => {
  show(); fireEvent.click(screen.getByRole("button",{name:"Delete Lease"}));
  fireEvent.click(screen.getByRole("button",{name:"Cancel"}));
  expect(mocks.remove).not.toHaveBeenCalled();
  expect(screen.queryByRole("dialog")).toBeNull();
});
it("disables delete while document processing runs", () => {
  show({...doc,stage:{name:"labelling",job_id:"job",completed:1,total:3,clause_count:3,
    explained_count:0,labelled_count:1,flagged_count:1,error:null,retry_action:null}});
  expect((screen.getByRole("button",{name:"Delete Lease"}) as HTMLButtonElement).disabled).toBe(true);
});
it("prevents duplicate deletion requests while confirmation is busy", async () => {
  mocks.remove.mockReturnValue(new Promise(() => {}));
  show(); fireEvent.click(screen.getByRole("button",{name:"Delete Lease"}));
  const confirm = screen.getByRole("button",{name:"Delete document"});
  fireEvent.click(confirm); fireEvent.click(confirm);
  await act(async () => {});
  expect(mocks.remove).toHaveBeenCalledTimes(1);
  expect(deleted).not.toHaveBeenCalled();
});
it("keeps a failed deletion open and retries only after another click", async () => {
  mocks.remove.mockRejectedValueOnce(new ApiError("Unavailable. Try again.",503,"database_unavailable",[],{retryable:true}))
    .mockResolvedValueOnce(undefined);
  show(); fireEvent.click(screen.getByRole("button",{name:"Delete Lease"}));
  fireEvent.click(screen.getByRole("button",{name:"Delete document"}));
  await screen.findByRole("alert");
  expect(screen.getByRole("dialog")).toBeTruthy();
  expect(deleted).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button",{name:"Try again"}));
  await act(async () => {});
  expect(mocks.remove).toHaveBeenCalledTimes(2);
  expect(deleted).toHaveBeenCalledWith("doc");
});
it("Escape cancels the confirmation without deleting", () => {
  show(); fireEvent.click(screen.getByRole("button",{name:"Delete Lease"}));
  fireEvent(screen.getByRole("dialog"),new Event("cancel",{bubbles:true,cancelable:true}));
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(mocks.remove).not.toHaveBeenCalled();
});
