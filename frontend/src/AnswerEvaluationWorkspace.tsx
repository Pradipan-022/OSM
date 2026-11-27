import { useEffect, useRef, useState } from "react";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import type { PDFDocumentProxy, RenderTask } from "pdfjs-dist";

import { api, apiBlob } from "./api";
import type {
  AnswerEvaluation,
  AnswerEvaluationSummary,
  ExtractedPageText,
} from "./types";

const MAX_FILE_BYTES = 25 * 1024 * 1024;
const MAX_PDF_PAGES = 100;
const IMAGE_BATCH_SIZE = 3;
type ExtractionProvider = "google" | "groq";
// PDF.js releases a canvas asynchronously after cancellation, so serialize its reuse.
const canvasRenderQueues = new WeakMap<HTMLCanvasElement, Promise<void>>();
const activeCanvasRenderTasks = new WeakMap<HTMLCanvasElement, RenderTask>();

function cancelCanvasRender(canvas: HTMLCanvasElement | null) {
  if (canvas) activeCanvasRenderTasks.get(canvas)?.cancel();
}

async function renderOnCanvas(
  canvas: HTMLCanvasElement,
  isActive: () => boolean,
  createTask: (canvas: HTMLCanvasElement) => RenderTask,
): Promise<void> {
  const previousRender = canvasRenderQueues.get(canvas) ?? Promise.resolve();
  const render = previousRender.catch(() => undefined).then(async () => {
    if (!isActive()) return;
    const task = createTask(canvas);
    activeCanvasRenderTasks.set(canvas, task);
    try {
      await task.promise;
    } finally {
      if (activeCanvasRenderTasks.get(canvas) === task) {
        activeCanvasRenderTasks.delete(canvas);
      }
    }
  });
  canvasRenderQueues.set(canvas, render);
  try {
    await render;
  } finally {
    if (canvasRenderQueues.get(canvas) === render) {
      canvasRenderQueues.delete(canvas);
    }
  }
}

function formatPages(pages: ExtractedPageText[]): string {
  return [...pages]
    .sort((left, right) => left.page_number - right.page_number)
    .map((page) => `--- Page ${page.page_number} ---\n${page.text}`)
    .join("\n\n");
}

async function renderPageImage(
  pdf: PDFDocumentProxy,
  pageNumber: number,
): Promise<Blob> {
  const page = await pdf.getPage(pageNumber);
  const viewport = page.getViewport({ scale: 1.5 });
  const canvas = document.createElement("canvas");
  canvas.width = Math.ceil(viewport.width);
  canvas.height = Math.ceil(viewport.height);
  const context = canvas.getContext("2d");
  if (!context) throw new Error("Unable to prepare a PDF page for extraction.");

  await page.render({ canvas, canvasContext: context, viewport }).promise;
  const image = await new Promise<Blob>((resolve, reject) => {
    canvas.toBlob(
      (blob) => {
        if (blob) resolve(blob);
        else reject(new Error("Unable to encode a PDF page for extraction."));
      },
      "image/jpeg",
      0.78,
    );
  });
  canvas.width = 0;
  canvas.height = 0;
  return image;
}

export function AnswerEvaluationWorkspace() {
  const [evaluations, setEvaluations] = useState<AnswerEvaluationSummary[]>([]);
  const [selectedEvaluation, setSelectedEvaluation] = useState<AnswerEvaluation | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [pdf, setPdf] = useState<PDFDocumentProxy | null>(null);
  const [provider, setProvider] = useState<ExtractionProvider>("groq");
  const [selectedPage, setSelectedPage] = useState(1);
  const [extractedText, setExtractedText] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let active = true;
    api<AnswerEvaluationSummary[]>("/api/admin/answer-evaluations")
      .then((items) => {
        if (active) setEvaluations(items);
      })
      .catch((reason: unknown) => {
        if (active) {
          setError(reason instanceof Error ? reason.message : "Unable to load approved extractions.");
        }
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    let cancelLoading: (() => Promise<void>) | undefined;
    setPdf(null);
    setSelectedPage(1);

    async function loadPdf() {
      if (!file) return;
      try {
        const pdfjs = await import("pdfjs-dist");
        pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;
        const bytes = new Uint8Array(await file.arrayBuffer());
        const loadingTask = pdfjs.getDocument({ data: bytes.slice() });
        cancelLoading = () => loadingTask.destroy();
        const document = await loadingTask.promise;
        if (document.numPages > MAX_PDF_PAGES) {
          await loadingTask.destroy();
          throw new Error(`PDFs are limited to ${MAX_PDF_PAGES} pages.`);
        }
        if (active) setPdf(document);
        else await loadingTask.destroy();
      } catch (reason) {
        if (active) {
          setError(reason instanceof Error ? reason.message : "Unable to open this PDF.");
        }
      }
    }

    void loadPdf();
    return () => {
      active = false;
      if (cancelLoading) void cancelLoading();
    };
  }, [file]);

  function startNewEvaluation() {
    setSelectedEvaluation(null);
    setFile(null);
    setPdf(null);
    setSelectedPage(1);
    setExtractedText("");
    setError("");
    setNotice("");
    if (fileInputRef.current) fileInputRef.current.value = "";
  }

  function selectPdf(nextFile: File | null) {
    setError("");
    setNotice("");
    setSelectedEvaluation(null);
    setExtractedText("");
    if (!nextFile) {
      setFile(null);
      setPdf(null);
      return;
    }
    if (!nextFile.name.toLowerCase().endsWith(".pdf")) {
      setError("Upload an answer-script PDF.");
      setFile(null);
      return;
    }
    if (nextFile.size > MAX_FILE_BYTES) {
      setError("The answer-script PDF exceeds the 25 MB upload limit.");
      setFile(null);
      return;
    }
    setFile(nextFile);
  }

  async function extractAnswers() {
    if (!file || !pdf) return;
    setBusy("Preparing PDF pages…");
    setError("");
    setNotice("");
    setExtractedText("");
    const extractedPages: ExtractedPageText[] = [];

    try {
      for (let firstPage = 1; firstPage <= pdf.numPages; firstPage += IMAGE_BATCH_SIZE) {
        const pageNumbers = Array.from(
          { length: Math.min(IMAGE_BATCH_SIZE, pdf.numPages - firstPage + 1) },
          (_, index) => firstPage + index,
        );
        setBusy(
          `Extracting pages ${firstPage}-${pageNumbers[pageNumbers.length - 1]} of ${pdf.numPages}…`,
        );
        const formData = new FormData();
        formData.set("provider", provider);
        for (const pageNumber of pageNumbers) {
          const image = await renderPageImage(pdf, pageNumber);
          formData.append("page_numbers", String(pageNumber));
          formData.append("page_images", image, `page-${pageNumber}.jpg`);
        }
        const result = await api<{ pages: ExtractedPageText[] }>(
          "/api/admin/answer-evaluations/extract",
          { method: "POST", body: formData },
        );
        extractedPages.push(...result.pages);
        setExtractedText(formatPages(extractedPages));
      }
      setNotice("Extraction complete. Review and edit the text before approval.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to extract answers from this PDF.");
    } finally {
      setBusy("");
    }
  }

  async function approveExtraction() {
    if (!file || !extractedText.trim() || selectedEvaluation) return;
    setBusy("Saving approved extraction…");
    setError("");
    setNotice("");
    try {
      const formData = new FormData();
      formData.set("pdf", file);
      formData.set("extracted_text", extractedText);
      const approved = await api<AnswerEvaluation>(
        "/api/admin/answer-evaluations",
        { method: "POST", body: formData },
      );
      setSelectedEvaluation(approved);
      setExtractedText(approved.extracted_text);
      setEvaluations((current) => [
        approved,
        ...current.filter((evaluation) => evaluation.id !== approved.id),
      ]);
      setNotice("Extraction approved and saved.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to approve this extraction.");
    } finally {
      setBusy("");
    }
  }

  async function openApprovedEvaluation(summary: AnswerEvaluationSummary) {
    setBusy("Loading approved extraction…");
    setError("");
    setNotice("");
    try {
      const [approved, blob] = await Promise.all([
        api<AnswerEvaluation>(`/api/admin/answer-evaluations/${summary.id}`),
        apiBlob(`/api/admin/answer-evaluations/${summary.id}/content`),
      ]);
      setSelectedEvaluation(approved);
      setExtractedText(approved.extracted_text);
      setFile(new File([blob], approved.original_filename, { type: "application/pdf" }));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load this approved extraction.");
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="answer-evaluation-workspace">
      {error && <p className="workspace-alert error" role="alert">{error}</p>}
      {notice && <p className="workspace-alert success" role="status">{notice}</p>}
      {busy && <p className="field-note" role="status">{busy}</p>}

      <section className="panel answer-evaluation-history">
        <div className="list-heading">
          <div>
            <h2>Approved answer extractions</h2>
            <p>Previously approved answer-script transcriptions.</p>
          </div>
          <button type="button" className="primary-button" onClick={startNewEvaluation} disabled={Boolean(busy)}>
            New extraction <span aria-hidden="true">+</span>
          </button>
        </div>
        {evaluations.length > 0 ? (
          <div className="answer-evaluation-records">
            {evaluations.map((evaluation) => (
              <button
                type="button"
                key={evaluation.id}
                className={`answer-evaluation-record ${selectedEvaluation?.id === evaluation.id ? "selected" : ""}`}
                aria-pressed={selectedEvaluation?.id === evaluation.id}
                disabled={Boolean(busy)}
                onClick={() => void openApprovedEvaluation(evaluation)}
              >
                <strong>{evaluation.original_filename}</strong>
                <small>{evaluation.page_count} pages · Approved {new Date(evaluation.created_at).toLocaleDateString()}</small>
              </button>
            ))}
          </div>
        ) : (
          <p className="field-note">No answer extractions have been approved yet.</p>
        )}
      </section>

      <section className="panel answer-evaluation-upload">
        <div>
          <h2>Student answer script</h2>
          <p>Upload a PDF and choose a model to transcribe its pages. Text is not saved until you approve it.</p>
        </div>
        <label htmlFor="answer-evaluation-pdf">Answer-script PDF</label>
        <input
          ref={fileInputRef}
          id="answer-evaluation-pdf"
          type="file"
          accept=".pdf,application/pdf"
          onChange={(event) => selectPdf(event.target.files?.[0] ?? null)}
          disabled={Boolean(busy) || Boolean(selectedEvaluation)}
        />
        {file && <span className="field-note">{file.name}</span>}
        <label htmlFor="answer-evaluation-provider">Extraction model</label>
        <select
          id="answer-evaluation-provider"
          value={provider}
          onChange={(event) => {
            const value = event.target.value;
            if (value === "google" || value === "groq") setProvider(value);
          }}
          disabled={Boolean(busy) || Boolean(selectedEvaluation)}
        >
          <option value="google">Google (Gemma)</option>
          <option value="groq">Groq</option>
        </select>
        <div className="answer-evaluation-upload-actions">
          <button
            type="button"
            className="primary-button"
            onClick={() => void extractAnswers()}
            disabled={!file || !pdf || Boolean(busy) || Boolean(selectedEvaluation)}
          >
            Extract answers
          </button>
        </div>
      </section>

      {file && pdf && (
        <div className="answer-evaluation-split">
          <section className="panel answer-evaluation-paper">
            <div className="assessment-panel-heading">
              <div>
                <h2>Answer-script PDF</h2>
                <p>Page {selectedPage} of {pdf.numPages}</p>
              </div>
            </div>
            <PdfCanvasPreview
              pdf={pdf}
              selectedPage={selectedPage}
              onSelectPage={setSelectedPage}
            />
          </section>

          <section className="panel answer-evaluation-text">
            <div className="assessment-panel-heading">
              <div>
                <h2>Extracted answers</h2>
                <p>{selectedEvaluation ? "Approved transcription" : "Editable draft - verify before approval"}</p>
              </div>
            </div>
            <textarea
              aria-label="Extracted answers"
              rows={24}
              value={extractedText}
              onChange={(event) => setExtractedText(event.target.value)}
              disabled={Boolean(selectedEvaluation) || Boolean(busy)}
              placeholder="Extracted answer text will appear here."
            />
            {selectedEvaluation ? (
              <p className="answer-evaluation-approved">Approved by {selectedEvaluation.approved_by}</p>
            ) : (
              <div className="answer-evaluation-approve-actions">
                <span className="field-note">Check the transcription against the PDF before finalizing.</span>
                <button
                  type="button"
                  className="primary-button"
                  onClick={() => void approveExtraction()}
                  disabled={!file || !extractedText.trim() || Boolean(busy)}
                >
                  Approve extraction
                </button>
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}

function PdfCanvasPreview({
  pdf,
  selectedPage,
  onSelectPage,
}: {
  pdf: PDFDocumentProxy;
  selectedPage: number;
  onSelectPage: (pageNumber: number) => void;
}) {
  const mainCanvasRef = useRef<HTMLCanvasElement>(null);
  const mainPageRef = useRef<HTMLDivElement>(null);
  const thumbnailRefs = useRef(new Map<number, HTMLCanvasElement>());
  const [targetWidth, setTargetWidth] = useState(640);
  const [error, setError] = useState("");

  useEffect(() => {
    const container = mainPageRef.current;
    if (!container) return;
    const observer = new ResizeObserver(([entry]) => {
      if (entry) setTargetWidth(Math.max(0, entry.contentRect.width - 24));
    });
    observer.observe(container);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!targetWidth || !mainCanvasRef.current) return;
    let active = true;
    const canvas = mainCanvasRef.current;

    async function drawPage() {
      try {
        const page = await pdf.getPage(selectedPage);
        if (!active) return;
        const originalViewport = page.getViewport({ scale: 1 });
        const viewport = page.getViewport({
          scale: Math.min(targetWidth / originalViewport.width, 1.5),
        });
        await renderOnCanvas(canvas, () => active, (targetCanvas) => {
          targetCanvas.width = Math.ceil(viewport.width);
          targetCanvas.height = Math.ceil(viewport.height);
          const context = targetCanvas.getContext("2d");
          if (!context) throw new Error("Unable to render this PDF page.");
          return page.render({
            canvas: targetCanvas,
            canvasContext: context,
            viewport,
          });
        });
        if (active) setError("");
      } catch (reason) {
        if (active) {
          setError(reason instanceof Error ? reason.message : "Unable to render this PDF page.");
        }
      }
    }

    void drawPage();
    return () => {
      active = false;
      cancelCanvasRender(canvas);
    };
  }, [pdf, selectedPage, targetWidth]);

  useEffect(() => {
    let active = true;
    const canvases = new Set<HTMLCanvasElement>();

    async function drawThumbnails() {
      try {
        for (let pageNumber = 1; pageNumber <= pdf.numPages; pageNumber += 1) {
          if (!active) return;
          const canvas = thumbnailRefs.current.get(pageNumber);
          if (!canvas) continue;
          canvases.add(canvas);
          const page = await pdf.getPage(pageNumber);
          if (!active) return;
          const originalViewport = page.getViewport({ scale: 1 });
          const scale = Math.min(88 / originalViewport.width, 116 / originalViewport.height);
          const viewport = page.getViewport({ scale });
          await renderOnCanvas(canvas, () => active, (targetCanvas) => {
            targetCanvas.width = Math.ceil(viewport.width);
            targetCanvas.height = Math.ceil(viewport.height);
            const context = targetCanvas.getContext("2d");
            if (!context) throw new Error("Unable to render PDF thumbnails.");
            return page.render({
              canvas: targetCanvas,
              canvasContext: context,
              viewport,
            });
          });
        }
      } catch (reason) {
        if (active) {
          setError(reason instanceof Error ? reason.message : "Unable to render PDF thumbnails.");
        }
      }
    }

    void drawThumbnails();
    return () => {
      active = false;
      canvases.forEach(cancelCanvasRender);
    };
  }, [pdf]);

  if (error) return <p className="workspace-alert error" role="alert">{error}</p>;
  return (
    <div className="answer-evaluation-pdf-viewer">
      <aside className="answer-evaluation-thumbnails" aria-label="PDF pages">
        {Array.from({ length: pdf.numPages }, (_, index) => {
          const pageNumber = index + 1;
          return (
            <button
              type="button"
              key={pageNumber}
              className={`answer-evaluation-thumbnail ${selectedPage === pageNumber ? "selected" : ""}`}
              aria-label={`Show page ${pageNumber}`}
              aria-pressed={selectedPage === pageNumber}
              onClick={() => onSelectPage(pageNumber)}
            >
              <canvas
                ref={(canvas) => {
                  if (canvas) thumbnailRefs.current.set(pageNumber, canvas);
                  else thumbnailRefs.current.delete(pageNumber);
                }}
              />
              <span>Page {pageNumber}</span>
            </button>
          );
        })}
      </aside>
      <div className="answer-evaluation-pdf-main" ref={mainPageRef}>
        <canvas ref={mainCanvasRef} aria-label={`Answer-script page ${selectedPage}`} />
      </div>
    </div>
  );
}
