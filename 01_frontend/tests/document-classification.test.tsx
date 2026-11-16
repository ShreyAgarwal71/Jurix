import { act } from 'react';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { ClassificationControls } from '../src/app/documents/[documentId]/classification-controls';
import { ClauseList } from '../src/app/documents/[documentId]/explanations';
import type { DocumentDetail, JobEnvelope } from '../src/lib/documents';

const mocks = vi.hoisted(() => ({ getToken: vi.fn(async () => 'token'),
  getSettings: vi.fn(), start: vi.fn(), getJob: vi.fn() }));
vi.mock('@clerk/nextjs', () => ({ useAuth: () => ({getToken: mocks.getToken}) }));
vi.mock('../src/lib/settings', () => ({getSettings: mocks.getSettings}));
// ClauseList's clause questions (T-128): no real request.
vi.mock('../src/lib/clause-questions', () => ({listClauseQuestions: async () => [],
  askClauseQuestion: async () => {throw new Error('Unexpected question');}}));
vi.mock('../src/lib/documents', async (original) => ({
  ...await original<typeof import('../src/lib/documents')>(),
  startClassification: mocks.start, getJob: mocks.getJob,
}));
const progress = {status: 'not_started' as const, job_id: null, jurisdiction: null,
  labelled: 0, flagged: 0, total: 2};
const detail: DocumentDetail = {
  document_id:'doc-1', title:'Lease', kind:'paste', format:'text', file_name:null,
  size_bytes:null, character_count:10, status:'ready', created_at:'2026-11-11T12:00:00Z',
  updated_at:'2026-11-11T12:00:00Z', clause_count:2, disclaimer:'Research, not legal advice.',
  text:'One. Two.', classification_progress:progress,
  explanation_progress:{status:'completed', explained:2,total:2,job_id:'explain'},
  clauses:[1,2].map(n => ({clause_id:`c${n}`,position:n,heading:null,text:`Text ${n}`,
    start_char:0,end_char:6,heading_path:[],section_position:null,is_continuation:false,risk:null})),
};
function job(status: JobEnvelope['status'] = 'queued'): JobEnvelope {
  return {job_id:'job-1',operation:'classify_document',resource_id:'doc-1',status,
    wait_seconds:0,progress:{completed:status === 'completed' ? 2 : 0,total:2,unit:'clauses'},
    result:null,error:null,created_at:'2026-11-11T12:00:00Z',updated_at:'2026-11-11T12:00:00Z',disclaimer:''};
}
beforeEach(() => {vi.resetAllMocks(); mocks.getToken.mockResolvedValue('token');
  mocks.getSettings.mockResolvedValue({default_jurisdiction:'US-IN'});});
afterEach(() => {cleanup(); vi.useRealTimers();});

it('uses Settings default and prevents duplicate starts', async () => {
  mocks.start.mockReturnValue(new Promise(() => {}));
  render(<ClassificationControls document={detail} onChanged={vi.fn()}/>);
  await act(async () => {});
  expect((screen.getByRole('combobox') as HTMLSelectElement).value).toBe('US-IN');
  const button = screen.getByRole('button', {name:'Label risky clauses'});
  fireEvent.click(button); fireEvent.click(button);
  await act(async () => {});
  expect(mocks.start).toHaveBeenCalledTimes(1);
  expect(mocks.start).toHaveBeenCalledWith('token','doc-1','US-IN');
});

it('preserves a manual selection when Settings arrives late', async () => {
  let resolve!: (value: {default_jurisdiction:string}) => void;
  mocks.getSettings.mockReturnValue(new Promise(r => {resolve=r;}));
  render(<ClassificationControls document={detail} onChanged={vi.fn()}/>);
  await act(async () => {});
  fireEvent.change(screen.getByRole('combobox'),{target:{value:'US-FED'}});
  await act(async () => {resolve({default_jurisdiction:'US-IN'});});
  expect((screen.getByRole('combobox') as HTMLSelectElement).value).toBe('US-FED');
});

it('follows a reopened job and stops polling on completion', async () => {
  vi.useFakeTimers();
  mocks.getJob.mockResolvedValue(job('completed'));
  const changed=vi.fn();
  render(<ClassificationControls document={{...detail, classification_progress:{...progress,
    status:'running',job_id:'job-1',jurisdiction:'US-IN'}}} onChanged={changed}/>);
  expect(screen.getByText('Labelled 0 of 2 clauses')).toBeTruthy();
  await act(async () => {await vi.advanceTimersByTimeAsync(2000);});
  expect(screen.getByText('All 2 clauses checked.')).toBeTruthy();
  expect(changed).toHaveBeenCalledTimes(1);
  await act(async () => {await vi.advanceTimersByTimeAsync(6000);});
  expect(mocks.getJob).toHaveBeenCalledTimes(1);
  expect(mocks.start).not.toHaveBeenCalled();
});

it('pauses after a poll failure and resumes the same job', async () => {
  vi.useFakeTimers();
  mocks.getJob.mockRejectedValue(new Error('Connection lost'));
  mocks.start.mockResolvedValue(job());
  render(<ClassificationControls document={{...detail,classification_progress:{...progress,
    status:'running',job_id:'job-1',jurisdiction:'US-IN'}}} onChanged={vi.fn()}/>);
  await act(async () => {await vi.advanceTimersByTimeAsync(2000);});
  expect(screen.getByRole('alert').textContent).toContain('Connection lost');
  fireEvent.click(screen.getByRole('button',{name:'Resume checking progress'}));
  await act(async () => {});
  expect(mocks.start).toHaveBeenCalledWith('token','doc-1','US-IN');
});

it('shows saved risks, all category meanings and filters in document order', async () => {
  const saved: DocumentDetail={...detail,classification_progress:{...progress,status:'completed',
    labelled:2,flagged:1,job_id:'job-1',jurisdiction:'US-IN'},clauses:[{...detail.clauses[0],
      risk:{category:'auto_renewal',reason:'It renews automatically.',created_at:detail.created_at}},detail.clauses[1]]};
  const {container}=render(<ClauseList document={saved} progress={saved.explanation_progress!} onChanged={vi.fn()}/>);
  expect(screen.getByText('1 of 2 clauses flagged')).toBeTruthy();
  expect(screen.getByText('Risk label (AI-written)')).toBeTruthy();
  expect(within(container.querySelector('dl')!).getAllByRole('term')).toHaveLength(5);
  fireEvent.click(screen.getByRole('checkbox',{name:'Flagged clauses only'}));
  expect(container.querySelectorAll('article')).toHaveLength(1);
  expect(screen.queryByRole('button',{name:'Clause 2'})).toBeNull();
  fireEvent.click(screen.getByRole('checkbox',{name:'Flagged clauses only'}));
  expect(container.querySelectorAll('article')).toHaveLength(2);
  expect(mocks.start).not.toHaveBeenCalled();
  await act(async () => {});
});
