import { useEffect, useRef, useState } from "react";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import type { PDFDocumentProxy, RenderTask } from "pdfjs-dist";

import { apiBlob } from "./api";
import type { AssessmentAsset, SourceRegion } from "./types";

type PdfSource = {
  mimeType: string;
  bytes?: Uint8Array;
  imageUrl?: string;
};

export function PdfOverlayViewer({
  asset,
  highlightRegions,
}: {
  asset: AssessmentAsset;
  highlightRegions: SourceRegion[];
}) {
  const [source, setSource] = useState<PdfSource | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    let imageUrl: string | undefined;
    setSource(null);
    setError("");

    async function load() {
      try {
        if (!asset.preview_url) {
          throw new Error("The question paper preview is unavailable.");
        }
        const blob = await apiBlob(asset.preview_url);
        const mimeType = blob.type || asset.preview_content_type || asset.content_type;
        if (mimeType.startsWith("image/")) {
          imageUrl = URL.createObjectURL(blob);
          if (active) setSource({ mimeType, imageUrl });
          else URL.revokeObjectURL(imageUrl);
        } else if (mimeType === "application/pdf") {
          const bytes = new Uint8Array(await blob.arrayBuffer());
          if (active) setSource({ mimeType, bytes });
        } else {
          throw new Error("This question paper format cannot be previewed.");
        }
        if (active) setError("");
      } catch (reason) {
        if (active) {
          setError(reason instanceof Error ? reason.message : "Unable to load the question paper.");
        }
      }
    }

    void load();
    return () => {
      active = false;
      if (imageUrl) URL.revokeObjectURL(imageUrl);
    };
  }, [asset.content_type, asset.preview_content_type, asset.preview_url]);

  if (error) return <p className="workspace-alert error" role="alert">{error}</p>;
  if (!source) return <p className="field-note">Loading question paper…</p>;
  if (source.imageUrl) {
    return (
      <div className="paper-image-page">
        <img src={source.imageUrl} alt={asset.original_filename} />
        <RegionOverlay regions={highlightRegions.filter((region) => region.page_number === 1)} />
      </div>
    );
  }
  if (!source.bytes) return <p className="field-note">Question paper data is unavailable.</p>;
  return <PdfPages bytes={source.bytes} highlightRegions={highlightRegions} />;
}

function PdfPages({
  bytes,
  highlightRegions,
}: {
  bytes: Uint8Array;
  highlightRegions: SourceRegion[];
}) {
  const [pdf, setPdf] = useState<PDFDocumentProxy | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    let cancelLoading: (() => Promise<void>) | undefined;
    setPdf(null);
    setError("");
    async function load() {
      try {
        const pdfjs = await import("pdfjs-dist");
        pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;
        const loadingTask = pdfjs.getDocument({ data: bytes.slice() });
        cancelLoading = () => loadingTask.destroy();
        const document = await loadingTask.promise;
        if (active) setPdf(document);
      } catch (reason) {
        if (active) {
          setError(reason instanceof Error ? reason.message : "Unable to render this PDF.");
        }
      }
    }
    void load();
    return () => {
      active = false;
      if (cancelLoading) void cancelLoading();
    };
  }, [bytes]);

  if (error) return <p className="workspace-alert error" role="alert">{error}</p>;
  if (!pdf) return <p className="field-note">Preparing PDF pages…</p>;
  return (
    <div className="pdf-pages">
      {Array.from({ length: pdf.numPages }, (_, index) => (
        <PdfPage
          key={index + 1}
          pdf={pdf}
          pageNumber={index + 1}
          highlightRegions={highlightRegions.filter((region) => region.page_number === index + 1)}
        />
      ))}
    </div>
  );
}

function PdfPage({
  pdf,
  pageNumber,
  highlightRegions,
}: {
  pdf: PDFDocumentProxy;
  pageNumber: number;
  highlightRegions: SourceRegion[];
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const pageRef = useRef<HTMLDivElement>(null);
  const [targetWidth, setTargetWidth] = useState(0);
  const [size, setSize] = useState<{ width: number; height: number } | null>(null);
  const [error, setError] = useState("");
  const regionKey = highlightRegions
    .map((region) => `${region.page_number}:${region.x}:${region.y}:${region.width}:${region.height}`)
    .join("|");

  useEffect(() => {
    const container = pageRef.current?.parentElement;
    if (!container) return;
    const observer = new ResizeObserver(([entry]) => {
      setTargetWidth(Math.max(0, entry.contentRect.width - 22));
    });
    observer.observe(container);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!targetWidth || !canvasRef.current) return;
    let active = true;
    let renderTask: RenderTask | undefined;

    async function draw() {
      try {
        const page = await pdf.getPage(pageNumber);
        const unscaled = page.getViewport({ scale: 1 });
        const scale = Math.min(targetWidth / unscaled.width, 1.5);
        const viewport = page.getViewport({ scale });
        const canvas = canvasRef.current;
        const context = canvas?.getContext("2d");
        if (!canvas || !context || !active) return;
        canvas.width = Math.ceil(viewport.width);
        canvas.height = Math.ceil(viewport.height);
        setSize({ width: viewport.width, height: viewport.height });
        renderTask = page.render({ canvas, canvasContext: context, viewport });
        await renderTask.promise;
      } catch (reason) {
        if (active) {
          setError(reason instanceof Error ? reason.message : "Unable to render a PDF page.");
        }
      }
    }

    void draw();
    return () => {
      active = false;
      renderTask?.cancel();
    };
  }, [pageNumber, pdf, targetWidth]);

  useEffect(() => {
    if (highlightRegions.length) {
      pageRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [regionKey]);

  if (error) return <p className="workspace-alert error" role="alert">{error}</p>;
  return (
    <div
      className="pdf-rendered-page"
      ref={pageRef}
      style={size ? { width: size.width, height: size.height } : undefined}
    >
      <canvas ref={canvasRef} aria-label={`Question paper page ${pageNumber}`} />
      {size && (
        <RegionOverlay regions={highlightRegions} />
      )}
      <span className="pdf-page-number">Page {pageNumber}</span>
    </div>
  );
}

function RegionOverlay({ regions }: { regions: SourceRegion[] }) {
  return (
    <svg
      className="question-region-overlay"
      viewBox="0 0 1000 1000"
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      {regions.map((region, index) => (
        <rect
          key={`${region.page_number}-${index}`}
          x={region.x * 1000}
          y={region.y * 1000}
          width={region.width * 1000}
          height={region.height * 1000}
          rx="8"
        />
      ))}
    </svg>
  );
}
