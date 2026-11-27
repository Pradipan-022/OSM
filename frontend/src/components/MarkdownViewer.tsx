import {
  lazy,
  Suspense,
  useEffect,
  useRef,
} from "react";
import type { KeyboardEvent } from "react";
import ReactMarkdown from "react-markdown";
import type { Components } from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import type { DocumentPage, ExtractionBlock } from "../types/document";
import Icon from "./Icon";

const MermaidDiagram = lazy(() => import("./MermaidDiagram"));

function MermaidCode({ chart }: { chart: string }) {
  return (
    <Suspense fallback={<div className="mermaid-loading">Loading diagram…</div>}>
      <MermaidDiagram chart={chart} />
    </Suspense>
  );
}

type MarkdownViewerProps = {
  page: DocumentPage;
  documentStatus: string;
  activeBlockId: string | null;
  onSelectBlock: (blockId: string | null) => void;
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
  activeBlockId,
  onSelectBlock,
  onLoadSampleBlocks,
  onClearSampleBlocks,
  hasSampleBlocks = false,
}: MarkdownViewerProps) {
  const cardRefs = useRef<Record<string, HTMLDivElement | null>>({});
  const blocks = [...page.blocks].sort(
    (left, right) => left.order_index - right.order_index,
  );
  const isEmpty = blocks.length === 0;

  useEffect(() => {
    if (activeBlockId) {
      cardRefs.current[activeBlockId]?.scrollIntoView({
        behavior: "smooth",
        block: "nearest",
      });
    }
  }, [activeBlockId]);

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
          <span className="markdown-page-pill">Page {page.page_number}</span>
          {!isEmpty && (
            <span className="markdown-block-count">
              {blocks.length} {blocks.length === 1 ? "block" : "blocks"}
            </span>
          )}
          <span className={`markdown-status markdown-status--${documentStatus}`}>
            <span />
            {documentStatus}
          </span>
          {hasSampleBlocks && onClearSampleBlocks ? (
            <button
              className="sample-blocks-toggle"
              onClick={onClearSampleBlocks}
              type="button"
            >
              Clear Sample
            </button>
          ) : isEmpty && onLoadSampleBlocks ? (
            <button
              className="sample-blocks-toggle"
              onClick={onLoadSampleBlocks}
              type="button"
            >
              Load Sample Blocks
            </button>
          ) : null}
        </div>
      </header>

      {isEmpty ? (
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
                {block.block_type === "sketch" ? (
                  block.crop_url ? (
                    <img
                      alt="Extracted freehand sketch"
                      className="sketch-crop-image"
                      src={block.crop_url}
                    />
                  ) : (
                    <div className="sketch-placeholder">
                      <Icon name="layers" />
                      <span>Freehand sketch region</span>
                      {sketchDimensions && (
                        <strong>
                          {sketchDimensions.width} × {sketchDimensions.height}px
                        </strong>
                      )}
                    </div>
                  )
                ) : (
                  <div className="markdown-prose">
                    <ReactMarkdown
                      components={markdownComponents}
                      rehypePlugins={[rehypeKatex]}
                      remarkPlugins={[remarkGfm, remarkMath]}
                    >
                      {block.markdown_content}
                    </ReactMarkdown>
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
