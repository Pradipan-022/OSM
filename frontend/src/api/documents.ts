import type { DocumentDetail } from "../types/document";

const API_BASE_URL = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(
  /\/+$/,
  "",
);

function errorMessage(responseText: string, status: number): string {
  try {
    const body: unknown = JSON.parse(responseText);
    if (
      typeof body === "object" &&
      body !== null &&
      "detail" in body &&
      typeof body.detail === "string"
    ) {
      return body.detail;
    }
  } catch {
    // Use the status-based message for non-JSON API responses.
  }
  return `Request failed (${status}).`;
}

export function uploadDocument(
  file: File,
  onProgress?: (progress: number) => void,
): Promise<DocumentDetail> {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    const formData = new FormData();
    formData.append("file", file);

    request.open("POST", `${API_BASE_URL}/api/documents/upload`);
    request.upload.addEventListener("progress", (event) => {
      if (event.lengthComputable && onProgress) {
        onProgress(Math.round((event.loaded / event.total) * 100));
      }
    });
    request.addEventListener("load", () => {
      if (request.status >= 200 && request.status < 300) {
        try {
          resolve(JSON.parse(request.responseText) as DocumentDetail);
        } catch {
          reject(new Error("The server returned an invalid document response."));
        }
        return;
      }
      reject(new Error(errorMessage(request.responseText, request.status)));
    });
    request.addEventListener("error", () => {
      reject(new Error("Could not reach the document service."));
    });
    request.addEventListener("abort", () => {
      reject(new Error("The upload was cancelled."));
    });
    request.send(formData);
  });
}

export async function fetchDocument(docId: string): Promise<DocumentDetail> {
  const response = await fetch(
    `${API_BASE_URL}/api/documents/${encodeURIComponent(docId)}`,
  );
  if (!response.ok) {
    throw new Error(errorMessage(await response.text(), response.status));
  }
  return (await response.json()) as DocumentDetail;
}

export async function extractDocument(
  docId: string,
  options?: { pageNumber?: number; provider?: "gemini" | "groq" },
): Promise<DocumentDetail> {
  const query = new URLSearchParams();
  if (options?.pageNumber !== undefined) {
    query.set("page_number", String(options.pageNumber));
  }
  if (options?.provider) {
    query.set("provider", options.provider);
  }
  const queryString = query.size > 0 ? `?${query.toString()}` : "";
  const response = await fetch(
    `${API_BASE_URL}/api/documents/${encodeURIComponent(docId)}/extract${queryString}`,
    { method: "POST" },
  );
  if (!response.ok) {
    throw new Error(errorMessage(await response.text(), response.status));
  }
  return (await response.json()) as DocumentDetail;
}
