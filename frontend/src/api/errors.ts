import type { ApiError } from "./client";

/** A failed API call, carrying the stable error code and request id (docs/architecture/03-api-design.md §4). */
export class ApiRequestError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string,
    readonly requestId?: string,
  ) {
    super(message);
    this.name = "ApiRequestError";
  }
}

function isApiError(body: unknown): body is ApiError {
  return (
    typeof body === "object" &&
    body !== null &&
    "error" in body &&
    typeof (body as ApiError).error?.message === "string"
  );
}

/** Turn an openapi-fetch error body + response into an ApiRequestError. */
export function toApiRequestError(body: unknown, response: Response): ApiRequestError {
  if (isApiError(body)) {
    const { code, message, request_id } = body.error;
    return new ApiRequestError(message, response.status, code, request_id);
  }
  return new ApiRequestError(
    `Request failed (${response.status})`,
    response.status,
    "UNKNOWN",
    response.headers.get("x-request-id") ?? undefined,
  );
}
