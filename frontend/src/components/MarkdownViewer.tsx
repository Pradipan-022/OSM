import {
  lazy,
  Suspense,
  useEffect,
  useRef,
  useState,
} from "react";
import type { KeyboardEvent } from "react";
import ReactMarkdown from "react-markdown";
import type { Components } from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import type {
  DocumentPage,
  DocumentViewMode,
  ExtractionBlock,
} from "../types/document";
import Icon from "./Icon";

const MermaidDiagram = lazy(() => import("./MermaidDiagram"));

function MermaidCode({ chart }: { chart: string }) {
  return (
    <Suspense fallback={<div className="mermaid-loading">Loading diagram…</div>}>
      <MermaidDiagram chart={chart} />
    </Suspense>
  );
}

function getMermaidSource(markdown: string): string {
  const content = markdown.trim();
  const match = content.match(/^```(?:mermaid)?\s*([\s\S]*?)\s*```$/i);
  return (match?.[1] ?? content).trim();
}

function getSafeCropSource(url: string): string {
  try {
    const parsedUrl = new URL(url);
    return `${parsedUrl.origin}${parsedUrl.pathname}`;
  } catch {
    return "Invalid image URL";
  }
}

function UnifiedMarkdownImage({
  src,
  alt,
}: {
  src?: string;
  alt?: string;
}) {
  const [hasError, setHasError] = useState(false);

  useEffect(() => setHasError(false), [src]);

  if (!src || hasError) {
    return (
      <div className="crop-image-error" role="alert">
        <strong>{alt || "Image"} unavailable</strong>
        <span>
          {src
            ? `Image request failed (HTTP status unavailable). Source: ${getSafeCropSource(src)}`
            : "No crop URL was provided for this block."}
        </span>
      </div>
    );
  }

  return (
    <img
      alt={alt ?? ""}
      className="unified-sketch-image"
      decoding="async"
      loading="lazy"
      onError={() => setHasError(true)}
      src={src}
    />
  );
}

type MarkdownViewerProps = {
  page: DocumentPage;
  documentStatus: string;
  pageCount: number;
  isExtracting: boolean;
  extractionError: string | null;
  viewMode: DocumentViewMode;
  activeBlockId: string | null;
  onSelectBlock: (blockId: string | null) => void;
  onExtract: (
    pageNumber?: number,
    provider?: "gemini" | "groq",
  ) => void;
  onViewModeChange: (mode: DocumentViewMode) => void;
  onLoadSampleBlocks?: () => void;
  onClearSampleBlocks?: () => void;
  hasSampleBlocks?: boolean;
};

const markdownComponents: Components = {
  pre({ children }) {
    return <>{children}</>;
  },
  code({ className, children, ...props }) {
    if (className?.split(/\s+/).includes("language-mermaid")) {
      return <MermaidCode chart={String(children).replace(/\n$/, "")} />;
    }

    if (className?.split(/\s+/).some((name) => name.startsWith("language-"))) {
      return (
        <pre className="markdown-code-block">
          <code className={className} {...props}>
            {children}
          </code>
        </pre>
      );
    }

    return (
      <code className={className} {...props}>
        {children}
      </code>
    );
  },
};

const BLOCK_LABELS: Record<ExtractionBlock["block_type"], string> = {
  txt: "Text",
  eq: "Equation",
  diag: "Diagram",
  sketch: "Sketch",
};

function assembleUnifiedMarkdown(blocks: ExtractionBlock[]): string {
  return blocks
    .map((block) => {
      const label = BLOCK_LABELS[block.block_type];
      const image = block.crop_url ? `![${label} crop](${block.crop_url})` : "";
      if (block.block_type === "sketch") {
        return image || "> **Sketch crop is unavailable.**";
      }

      if (block.block_type === "diag") {
        const source = getMermaidSource(block.markdown_content);
        const diagram = source ? `\`\`\`mermaid\n${source}\n\`\`\`` : "";
        return [image, diagram || (image ? "" : "> **Diagram content is unavailable.**")]
          .filter(Boolean)
          .join("\n\n");
      }

      const content =
        block.markdown_content.trim() || `_${label} content is not available._`;
      return [content, image].filter(Boolean).join("\n\n");
    })
    .join("\n\n");
}

function getUnifiedBlockMarkdown(block: ExtractionBlock): string {
  if (block.block_type !== "diag") return block.markdown_content.trim();

  const source = getMermaidSource(block.markdown_content);
  return source ? `\`\`\`mermaid\n${source}\n\`\`\`` : "";
}

function getSketchDimensions(page: DocumentPage, block: ExtractionBlock) {
  const [ymin, xmin, ymax, xmax] = block.bbox;
  return {
    width: Math.round(((xmax - xmin) / 1000) * page.width),
    height: Math.round(((ymax - ymin) / 1000) * page.height),
  };
}

export default function MarkdownViewer({
  page,
  documentStatus,
  pageCount,
  isExtracting,
  extractionError,
  viewMode,
  activeBlockId,
  onSelectBlock,
  onExtract,
  onViewModeChange,
  onLoadSampleBlocks,
  onClearSampleBlocks,
  hasSampleBlocks = false,
}: MarkdownViewerProps) {
  const cardRefs = useRef<Record<string, HTMLDivElement | null>>({});
  const [provider, setProvider] = useState<"auto" | "gemini" | "groq">("auto");
  const [failedCropUrls, setFailedCropUrls] = useState<Record<string, string>>({});
  const [copyFeedback, setCopyFeedback] = useState<"" | "copied" | "failed">("");
  const blocks = [...page.blocks].sort(
    (left, right) => left.order_index - right.order_index,
  );
  const isEmpty = blocks.length === 0;
  const extractionBusy = isExtracting || documentStatus === "extracting";
  const unifiedMarkdown = assembleUnifiedMarkdown(blocks);

  useEffect(() => {
    if (activeBlockId) {
      cardRefs.current[activeBlockId]?.scrollIntoView({
        behavior: "smooth",
        block: "nearest",
      });
    }
  }, [activeBlockId]);

  useEffect(() => {
    if (!copyFeedback) return;
    const timeout = window.setTimeout(() => setCopyFeedback(""), 1600);
    return () => window.clearTimeout(timeout);
  }, [copyFeedback]);

  const copyUnifiedMarkdown = async () => {
    try {
      await navigator.clipboard.writeText(unifiedMarkdown);
      setCopyFeedback("copied");
    } catch {
      setCopyFeedback("failed");
    }
  };

  const handleCardKeyDown = (
    event: KeyboardEvent<HTMLDivElement>,
    block: ExtractionBlock,
  ) => {
    if (event.target !== event.currentTarget) return;
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      onSelectBlock(activeBlockId === block.id ? null : block.id);
    }
  };

  return (
    <section className="markdown-viewer" aria-label="Extracted content">
      <header className="markdown-viewer-header">
        <div className="markdown-viewer-title">
          <span className="panel-kicker">DOCUMENT VIEW</span>
          <h2>Extracted Content</h2>
        </div>
        <div className="markdown-viewer-meta">
          <div className="viewer-mode-toggle" role="group" aria-label="Document view mode">
            <button
              aria-pressed={viewMode === "blocks"}
              className={viewMode === "blocks" ? "is-active" : ""}
              onClick={() => onViewModeChange("blocks")}
              type="button"
            >
              BBox Blocks
            </button>
            <button
              aria-pressed={viewMode === "unified"}
              className={viewMode === "unified" ? "is-active" : ""}
              onClick={() => onViewModeChange("unified")}
              type="button"
            >
              Unified .md
            </button>
          </div>
          <span className="markdown-page-pill">Page {page.page_number}</span>
          {viewMode === "blocks" && !isEmpty && (
            <span className="markdown-block-count">
              {blocks.length} {blocks.length === 1 ? "block" : "blocks"}
            </span>
          )}
          <span className={`markdown-status markdown-status--${documentStatus}`}>
            <span />
            {documentStatus}
          </span>
          <label className="provider-selector">
            <span className="sr-only">Extraction provider</span>
            <select
              aria-label="Extraction provider"
              disabled={extractionBusy}
              onChange={(event) =>
                setProvider(event.target.value as "auto" | "gemini" | "groq")
              }
              value={provider}
            >
              <option value="auto">Auto (Gemma → Qwen)</option>
              <option value="gemini">Gemma</option>
              <option value="groq">Qwen</option>
            </select>
          </label>
          <button
            className="extract-button"
            disabled={extractionBusy}
            onClick={() =>
              onExtract(
                page.page_number,
                provider === "auto" ? undefined : provider,
              )
            }
            type="button"
          >
            {extractionBusy && <span className="extract-spinner" aria-hidden="true" />}
            {extractionBusy ? "Extracting…" : "Extract Page"}
          </button>
          {pageCount > 1 && (
            <button
              className="extract-button extract-button--secondary"
              disabled={extractionBusy}
              onClick={() =>
                onExtract(undefined, provider === "auto" ? undefined : provider)
              }
              type="button"
            >
              Extract All
            </button>
          )}
          {viewMode === "unified" && (
            <button
              aria-live="polite"
              className="copy-markdown-button"
              onClick={() => void copyUnifiedMarkdown()}
              type="button"
            >
              {copyFeedback === "copied"
                ? "Copied!"
                : copyFeedback === "failed"
                  ? "Copy failed"
                  : "Copy .md"}
            </button>
          )}
          {viewMode === "blocks" && hasSampleBlocks && onClearSampleBlocks ? (
            <button
              className="sample-blocks-toggle"
              disabled={extractionBusy}
              onClick={onClearSampleBlocks}
              type="button"
            >
              Clear Sample
            </button>
          ) : viewMode === "blocks" && isEmpty && onLoadSampleBlocks ? (
            <button
              className="sample-blocks-toggle"
              disabled={extractionBusy}
              onClick={onLoadSampleBlocks}
              type="button"
            >
              Load Sample Blocks
            </button>
          ) : null}
        </div>
      </header>

      {extractionError && (
        <p className="extraction-error" role="alert">
          {extractionError}
        </p>
      )}

      {viewMode === "unified" ? (
        <div className="unified-markdown-scroll">
          <article
            aria-label={`Unified Markdown for page ${page.page_number}`}
            className="unified-markdown-card glass-panel"
          >
            {unifiedMarkdown ? (
              <div className="markdown-prose unified-markdown-content">
                {blocks.map((block) => {
                  const label = BLOCK_LABELS[block.block_type];
                  const content = getUnifiedBlockMarkdown(block);

                  return (
                    <div className="unified-markdown-segment" key={block.id}>
                      {content ? (
                        <ReactMarkdown
                          components={markdownComponents}
                          rehypePlugins={[rehypeKatex]}
                          remarkPlugins={[remarkGfm, remarkMath]}
                        >
                          {content}
                        </ReactMarkdown>
                      ) : block.block_type !== "sketch" && !block.crop_url ? (
                        <p>
                          <strong>{label} content is unavailable.</strong>
                        </p>
                      ) : null}
                      {block.crop_url || block.block_type === "sketch" ? (
                        <UnifiedMarkdownImage
                          alt={`${label} crop`}
                          src={block.crop_url ?? undefined}
                        />
                      ) : null}
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="block-empty-placeholder" role="status">
                No extracted Markdown is available for this page yet.
              </div>
            )}
          </article>
        </div>
      ) : isEmpty ? (
        <div className="markdown-empty-state">
          <div className="markdown-empty-card glass-panel">
            <div className="placeholder-icon">
              <Icon name="layers" />
            </div>
            <span className="panel-kicker">READY FOR EXTRACTION</span>
            <h3>Page {page.page_number} is ready</h3>
            <p>
              {page.width} × {page.height}px · Extracted answers will appear here
              when processing is available.
            </p>
            {onLoadSampleBlocks && (
              <button
                className="sample-blocks-button"
                disabled={extractionBusy}
                onClick={onLoadSampleBlocks}
                type="button"
              >
                <Icon name="sparkles" />
                Load sample blocks
              </button>
            )}
          </div>
        </div>
      ) : (
        <div className="markdown-block-list">
          {blocks.map((block) => {
            const isSelected = block.id === activeBlockId;
            const [ymin, xmin, ymax, xmax] = block.bbox;
            const sketchDimensions =
              block.block_type === "sketch" ? getSketchDimensions(page, block) : null;
            const mermaidSource =
              block.block_type === "diag"
                ? getMermaidSource(block.markdown_content)
                : "";
            const cropUrl = block.crop_url;
            const cropFailed =
              cropUrl !== null && failedCropUrls[block.id] === cropUrl;

            return (
              <div
                aria-pressed={isSelected}
                className={`markdown-block-card markdown-block-card--${block.block_type}${
                  isSelected ? " is-selected" : ""
                }`}
                key={block.id}
                onClick={() =>
                  onSelectBlock(isSelected ? null : block.id)
                }
                onKeyDown={(event) => handleCardKeyDown(event, block)}
                ref={(element) => {
                  cardRefs.current[block.id] = element;
                }}
                role="button"
                tabIndex={0}
              >
                <div className="markdown-block-meta">
                  <span
                    className={`block-type-badge block-type-badge--${block.block_type}`}
                  >
                    {BLOCK_LABELS[block.block_type]}
                  </span>
                  <code>
                    [{ymin}, {xmin}, {ymax}, {xmax}]
                  </code>
                </div>
                {cropUrl ? (
                  cropFailed ? (
                    <div className="crop-image-error" role="alert">
                      <strong>{BLOCK_LABELS[block.block_type]} crop unavailable</strong>
                      <span>
                        Image request failed (HTTP status unavailable). Source:{" "}
                        {getSafeCropSource(cropUrl)}. Reload or re-extract this page.
                      </span>
                    </div>
                  ) : (
                    <img
                      alt={`Extracted ${BLOCK_LABELS[block.block_type].toLowerCase()} crop`}
                      className="sketch-crop-image"
                      decoding="async"
                      loading="lazy"
                      onError={() =>
                        setFailedCropUrls((current) => ({
                          ...current,
                          [block.id]: cropUrl,
                        }))
                      }
                      src={cropUrl}
                    />
                  )
                ) : block.block_type === "sketch" ? (
                  <div className="sketch-placeholder" role="status">
                    <Icon name="layers" />
                    <span>Sketch crop is not available</span>
                    {sketchDimensions && (
                      <strong>
                        {sketchDimensions.width} × {sketchDimensions.height}px
                      </strong>
                    )}
                  </div>
                ) : block.block_type === "diag" && mermaidSource ? (
                  <div className="markdown-prose">
                    <MermaidCode chart={mermaidSource} />
                  </div>
                ) : block.markdown_content.trim() ? (
                  <div className="markdown-prose">
                    <ReactMarkdown
                      components={markdownComponents}
                      rehypePlugins={[rehypeKatex]}
                      remarkPlugins={[remarkGfm, remarkMath]}
                    >
                      {block.markdown_content}
                    </ReactMarkdown>
                  </div>
                ) : (
                  <div className="block-empty-placeholder" role="status">
                    {BLOCK_LABELS[block.block_type]} content is empty for this block
                    ([{ymin}, {xmin}, {ymax}, {xmax}]).
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
