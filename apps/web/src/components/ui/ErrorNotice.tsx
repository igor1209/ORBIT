import { ApiError } from "../../lib/api";

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof TypeError) return "Can't reach the ORBIT API. Check that it is running.";
  return "Something went wrong. Try again.";
}

export function ErrorNotice({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  return (
    <div
      role="alert"
      className="flex items-center justify-between gap-4 rounded-lg border border-danger/30 bg-danger/5 px-4 py-3 text-[13px]"
    >
      <span className="text-fg">{errorMessage(error)}</span>
      {onRetry && (
        <button onClick={onRetry} className="font-medium text-fg-muted hover:text-fg">
          Retry
        </button>
      )}
    </div>
  );
}
