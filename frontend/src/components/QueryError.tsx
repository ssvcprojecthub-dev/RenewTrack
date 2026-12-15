import { ApiRequestError } from "@/api/errors";

/** Error state for a failed query: the API's message, its request id for support, and Retry. */
export function QueryError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const message = error instanceof Error ? error.message : "Something went wrong.";
  const requestId = error instanceof ApiRequestError ? error.requestId : undefined;
  return (
    <div role="alert" className="rounded border border-status-expired bg-red-50 p-4">
      <p className="font-medium">
        <span aria-hidden="true">⛔ </span>
        Could not load this data: {message}
      </p>
      {requestId && (
        <p className="mt-1 text-sm text-gray-700">
          Request ID: <code>{requestId}</code>
        </p>
      )}
      <button
        type="button"
        onClick={onRetry}
        className="mt-3 rounded border border-gray-500 bg-white px-3 py-1 text-sm font-medium hover:bg-gray-100"
      >
        Try again
      </button>
    </div>
  );
}
