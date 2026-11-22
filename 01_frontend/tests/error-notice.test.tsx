import {cleanup, fireEvent, render, screen} from '@testing-library/react';
import {afterEach, expect, it, vi} from 'vitest';
import {ErrorNotice} from '../src/app/components/error-notice';
import {ApiError} from '../src/lib/api';
afterEach(cleanup);
it('shows the failure and separate reference, retrying only on an explicit click',()=>{
  const retry=vi.fn();
  render(<ErrorNotice error={new ApiError('Search failed. Try again.',503,'model_unavailable',[],{retryable:true,requestId:'req-test'})} onRetry={retry}/>);
  expect(screen.getByRole('alert').textContent).toBe('Search failed. Try again.');
  expect(screen.getByText('Reference: model_unavailable, request req-test')).toBeTruthy();
  expect(retry).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button',{name:'Try again'}));
  expect(retry).toHaveBeenCalledTimes(1);
});
it('does not offer retries for a nonretryable API failure',()=>{
  render(<ErrorNotice error={new ApiError('Name is required.',422,'validation_error',[],{retryable:false})} onRetry={vi.fn()}/>);
  expect(screen.queryByRole('button')).toBeNull();
  expect(screen.getByText('Reference: validation_error, request unavailable')).toBeTruthy();
});
it('does not invent references or retries for local validation',()=>{
  render(<ErrorNotice error='Note is required.' onRetry={vi.fn()}/>);
  expect(screen.getByRole('alert').textContent).toBe('Note is required.');
  expect(screen.queryByText(/Reference:/)).toBeNull();
  expect(screen.queryByRole('button')).toBeNull();
});
it('disables retry while its action is already running',()=>{
  const retry=vi.fn();
  render(<ErrorNotice error={new ApiError('Temporary failure.',503,'model_unavailable',[],{retryable:true})} onRetry={retry} retrying/>);
  const button=screen.getByRole('button',{name:'Retrying…'}) as HTMLButtonElement;
  expect(button.disabled).toBe(true);
  fireEvent.click(button);
  expect(retry).not.toHaveBeenCalled();
});
it.each([null,undefined,''])('does not render an absent error (%s)',error=>{
  const {container}=render(<ErrorNotice error={error}/>);
  expect(container.innerHTML).toBe('');
});
