// Clerk reports a refused form field (a wrong password, an address already taken, an
// expired code) inside `errors`; the error object's own `code` is then only
// "api_response_error". Errors of other kinds (a network failure, for example) carry
// their code on the object itself, so that is the fallback.
type ClerkRefusal = { code: string; errors?: { code: string }[] };

export function clerkErrorCode(error: ClerkRefusal): string {
  return error.errors?.[0]?.code ?? error.code;
}
