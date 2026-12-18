import { lazy, Suspense, useEffect, useRef, useState } from "react";
import type {
  ChangeEvent,
  DragEvent,
  KeyboardEvent as ReactKeyboardEvent,
} from "react";
import { extractDocument, uploadDocument } from "../api/documents";
import type {
  DocumentDetail,
  DocumentPage,
  DocumentViewMode,
  ExtractionBlock,
} from "../types/document";
import DocumentCanvas from "./DocumentCanvas";
import HoverThumbnailDrawer from "./HoverThumbnailDrawer";
import Icon from "./Icon";

const MarkdownViewer = lazy(() => import("./MarkdownViewer"));

type IngestionWorkspaceProps = {
  document: DocumentDetail | null;
  onDocumentLoaded: (document: DocumentDetail) => void;
};

const ACCEPTED_TYPES = new Set(["application/pdf", "image/png", "image/jpeg", "image/webp"]);
const ACCEPTED_EXTENSIONS = new Set(["pdf", "png", "jpg", "jpeg", "webp"]);
const MAX_FILE_SIZE = 30 * 1024 * 1024;

function createSampleBlocks(page: DocumentPage): ExtractionBlock[] {
  const sampleId = `${page.id}-sample`;
  return [
    {
      id: `${sampleId}-text`,
      order_index: 0,
      block_type: "txt",
      bbox: [70, 80, 230, 920],
      markdown_content:
        "## Question 1\n\nThe conservation principle states that energy changes form but is not lost. The measured result is consistent with Einstein's relation, $E = mc^2$.",
      crop_url: null,
    },
    {
      id: `${sampleId}-equation`,
      order_index: 1,
      block_type: "eq",
      bbox: [260, 100, 430, 900],
      markdown_content: String.raw`The Gaussian integral follows from squaring the integral and changing to polar coordinates:

$$
\int_0^\infty e^{-x^2}\,dx = \frac{\sqrt{\pi}}{2}
$$`,
      crop_url: null,
    },
    {
      id: `${sampleId}-diagram`,
      order_index: 2,
      block_type: "diag",
      bbox: [460, 90, 710, 910],
      markdown_content:
        "```mermaid\ngraph TD; Start-->Process; Process-->Result;\n```",
      crop_url: null,
    },
    {
      id: `${sampleId}-sketch`,
      order_index: 3,
      block_type: "sketch",
      bbox: [740, 140, 930, 860],
      markdown_content:
        "Freehand circuit sketch with a battery, resistor, and two marked nodes.",
      crop_url: null,
    },
  ];
}

export default function IngestionWorkspace({
  document,
  onDocumentLoaded,
}: IngestionWorkspaceProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const drawerCloseTimerRef = useRef<number | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [isExtracting, setIsExtracting] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [extractionError, setExtractionError] = useState<string | null>(null);
  const [activePageNumber, setActivePageNumber] = useState(1);
  const [activeBlockId, setActiveBlockId] = useState<string | null>(null);
  const [viewMode, setViewMode] = useState<DocumentViewMode>("blocks");
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [sampleBlocksByPage, setSampleBlocksByPage] = useState<
    Record<string, ExtractionBlock[]>
  >({});

  const openDrawer = () => {
    if (drawerCloseTimerRef.current !== null) {
      window.clearTimeout(drawerCloseTimerRef.current);
      drawerCloseTimerRef.current = null;
    }
    setIsDrawerOpen(true);
  };

  const scheduleDrawerClose = () => {
    if (drawerCloseTimerRef.current !== null) {
      window.clearTimeout(drawerCloseTimerRef.current);
    }
    drawerCloseTimerRef.current = window.setTimeout(() => {
      setIsDrawerOpen(false);
      drawerCloseTimerRef.current = null;
    }, 180);
  };

  useEffect(
    () => () => {
      if (drawerCloseTimerRef.current !== null) {
        window.clearTimeout(drawerCloseTimerRef.current);
      }
    },
    [],
  );

  useEffect(() => {
    if (!document) return;
    const handlePageShortcut = (event: globalThis.KeyboardEvent) => {
      const target = event.target;
      if (
        target instanceof HTMLElement &&
        (target.isContentEditable || target.closest("input, textarea, select"))
      ) {
        return;
      }
      if (event.key === "PageUp") {
        event.preventDefault();
        setActivePageNumber((current) => Math.max(1, current - 1));
        setActiveBlockId(null);
      } else if (event.key === "PageDown") {
        event.preventDefault();
        setActivePageNumber((current) => Math.min(document.page_count, current + 1));
        setActiveBlockId(null);
      }
    };
    window.addEventListener("keydown", handlePageShortcut);
    return () => window.removeEventListener("keydown", handlePageShortcut);
  }, [document]);

  const handleUpload = async (file: File) => {
    setUploadError(null);
    setExtractionError(null);
    setUploadProgress(0);

    const extension = file.name.split(".").pop()?.toLowerCase() ?? "";
    if (!ACCEPTED_EXTENSIONS.has(extension) || (file.type && !ACCEPTED_TYPES.has(file.type))) {
      setUploadError("Choose a PDF, PNG, JPEG, or WEBP file.");
      return;
    }
    if (file.size > MAX_FILE_SIZE) {
      setUploadError("Files must be 30 MB or smaller.");
      return;
    }

    setIsUploading(true);
    try {
      const uploadedDocument = await uploadDocument(file, setUploadProgress);
      onDocumentLoaded(uploadedDocument);
    } catch (error) {
      setUploadError(
        error instanceof Error ? error.message : "The document could not be uploaded.",
      );
    } finally {
      setIsUploading(false);
    }
  };

  const handleExtraction = async (
    pageNumber?: number,
    provider?: "gemini" | "groq",
  ) => {
    if (!document || isExtracting) return;
    setIsExtracting(true);
    setExtractionError(null);
    try {
      const extractedDocument = await extractDocument(document.id, {
        pageNumber,
        provider,
      });
      setSampleBlocksByPage({});
      setActiveBlockId(null);
      onDocumentLoaded(extractedDocument);
    } catch (error) {
      setExtractionError(
        error instanceof Error ? error.message : "The document could not be extracted.",
      );
    } finally {
      setIsExtracting(false);
    }
  };

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) void handleUpload(file);
    event.target.value = "";
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    const file = event.dataTransfer.files[0];
    if (file) void handleUpload(file);
  };

  if (document) {
    const storedPage = document.pages.find(
      (page) => page.page_number === activePageNumber,
    );
    const sampleBlocks = storedPage
      ? sampleBlocksByPage[storedPage.id]
      : undefined;
    const currentPage = storedPage
      ? {
          ...storedPage,
          blocks: sampleBlocks ?? storedPage.blocks,
        }
      : undefined;

    const selectPage = (pageNumber: number) => {
      setActivePageNumber(pageNumber);
      setActiveBlockId(null);
      setIsDrawerOpen(false);
    };

    const loadSampleBlocks = () => {
      if (!storedPage) return;
      setSampleBlocksByPage((current) => ({
        ...current,
        [storedPage.id]: createSampleBlocks(storedPage),
      }));
      setActiveBlockId(null);
    };

    const clearSampleBlocks = () => {
      if (!storedPage) return;
      setSampleBlocksByPage((current) => {
        const next = { ...current };
        delete next[storedPage.id];
        return next;
      });
      setActiveBlockId(null);
    };

    const changeViewMode = (nextViewMode: DocumentViewMode) => {
      setViewMode(nextViewMode);
      if (nextViewMode === "unified") setActiveBlockId(null);
    };

    return (
      <div className="split-workspace" id="answer-sheet-ingestion">
        <div className="split-pane left-document-pane">
          {currentPage ? (
            <>
              <DocumentCanvas
                activeBlockId={activeBlockId}
                currentPage={activePageNumber}
                onPageChange={selectPage}
                onSelectBlock={setActiveBlockId}
                onThumbnailTriggerEnter={openDrawer}
                onThumbnailTriggerLeave={scheduleDrawerClose}
                page={
                  viewMode === "unified"
                    ? { ...currentPage, blocks: [] }
                    : currentPage
                }
                totalPages={document.page_count}
              />
              <HoverThumbnailDrawer
                activePageNumber={activePageNumber}
                isOpen={isDrawerOpen}
                onMouseEnter={openDrawer}
                onMouseLeave={scheduleDrawerClose}
                onSelectPage={selectPage}
                pages={document.pages}
              />
            </>
          ) : (
            <div className="empty-pages-message" role="status">
              No page previews are available for this document.
            </div>
          )}
        </div>
        {currentPage && (
          <div className="split-pane">
            <Suspense
              fallback={
                <div className="markdown-viewer-loading" role="status">
                  Preparing extracted content…
                </div>
              }
            >
              <MarkdownViewer
                activeBlockId={activeBlockId}
                documentStatus={document.status}
                extractionError={extractionError}
                hasSampleBlocks={sampleBlocks !== undefined}
                isExtracting={isExtracting}
                onExtract={handleExtraction}
                onClearSampleBlocks={clearSampleBlocks}
                onLoadSampleBlocks={loadSampleBlocks}
                onSelectBlock={setActiveBlockId}
                pageCount={document.page_count}
                page={currentPage}
                viewMode={viewMode}
                onViewModeChange={changeViewMode}
              />
            </Suspense>
          </div>
        )}
      </div>
    );
  }

  return (
    <section className="upload-workspace" id="answer-sheet-ingestion">
      <div className="upload-welcome">
        <span className="eyebrow">
          <span className="eyebrow-dot" />
          YOUR WORKSPACE
        </span>
        <h1>Answer sheet ingestion</h1>
        <p>Upload an answer sheet to open the document review workspace.</p>
      </div>
      <div
        className={`upload-card glass-panel${isDragging ? " is-dragging" : ""}`}
        onClick={() => {
          if (!isUploading) inputRef.current?.click();
        }}
        onDragEnter={(event) => {
          event.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null)) {
            setIsDragging(false);
          }
        }}
        onDragOver={(event) => event.preventDefault()}
        onDrop={handleDrop}
        onKeyDown={(event: ReactKeyboardEvent<HTMLDivElement>) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            inputRef.current?.click();
          }
        }}
        role="button"
        tabIndex={0}
      >
        <input
          accept=".pdf,.png,.jpg,.jpeg,.webp,application/pdf,image/png,image/jpeg,image/webp"
          aria-label="Choose an answer sheet"
          className="file-input"
          disabled={isUploading}
          onChange={handleFileChange}
          ref={inputRef}
          type="file"
        />
        <div className="upload-glyph">
          <Icon name={isUploading ? "layers" : "upload"} />
          <span className="upload-glyph-sparkle">
            <Icon name="sparkles" />
          </span>
        </div>
        <h2>{isUploading ? "Uploading your document…" : "Drop your answer sheet here"}</h2>
        <p>
          {isUploading
            ? "Preparing your pages for review."
            : "Drag and drop a file, or choose one from your device."}
        </p>
        {!isUploading && (
          <span
            aria-hidden="true"
            className="upload-select-button"
          >
            <Icon name="folder" />
            Choose file
          </span>
        )}
        <div className="file-types">
          <span>PDF</span>
          <span>PNG</span>
          <span>JPEG</span>
          <span>WEBP</span>
          <span>MAX 30 MB</span>
        </div>
        {isUploading && (
          <div
            aria-label={`Upload progress: ${uploadProgress}%`}
            aria-valuemax={100}
            aria-valuemin={0}
            aria-valuenow={uploadProgress}
            className="upload-progress"
            role="progressbar"
          >
            <span style={{ width: `${uploadProgress}%` }} />
          </div>
        )}
        {uploadError && (
          <p className="upload-error" role="alert">
            <Icon name="x" />
            {uploadError}
          </p>
        )}
      </div>
    </section>
  );
}
