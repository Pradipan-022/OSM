import { useCallback, useEffect, useRef, useState } from "react";
import type { MouseEvent, PointerEvent } from "react";
import Icon from "./Icon";
import type { DocumentPage } from "../types/document";

type Rotation = 0 | 90 | 180 | 270;

type ViewTransform = {
  scale: number;
  offsetX: number;
  offsetY: number;
  rotation: Rotation;
};

type DragState = {
  pointerId: number;
  startX: number;
  startY: number;
  offsetX: number;
  offsetY: number;
  moved: boolean;
};

type DocumentCanvasProps = {
  page: DocumentPage;
  currentPage: number;
  totalPages: number;
  activeBlockId: string | null;
  onSelectBlock: (blockId: string | null) => void;
  onPageChange: (pageNumber: number) => void;
  onThumbnailTriggerEnter: () => void;
  onThumbnailTriggerLeave: () => void;
};

const MIN_SCALE = 0.08;
const MAX_SCALE = 8;
const BLOCK_COLORS = {
  txt: { fill: "rgba(72, 152, 193, 0.14)", stroke: "rgba(124, 207, 240, 0.9)" },
  eq: { fill: "rgba(134, 101, 218, 0.15)", stroke: "rgba(184, 153, 255, 0.9)" },
  diag: { fill: "rgba(75, 181, 145, 0.14)", stroke: "rgba(124, 224, 191, 0.92)" },
  sketch: { fill: "rgba(215, 159, 81, 0.14)", stroke: "rgba(247, 190, 111, 0.92)" },
};

export default function DocumentCanvas({
  page,
  currentPage,
  totalPages,
  activeBlockId,
  onSelectBlock,
  onPageChange,
  onThumbnailTriggerEnter,
  onThumbnailTriggerLeave,
}: DocumentCanvasProps) {
  const viewportRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const imageRef = useRef<HTMLImageElement | null>(null);
  const frameRef = useRef<number | null>(null);
  const drawRef = useRef<() => void>(() => undefined);
  const devicePixelRatioRef = useRef(1);
  const viewportSizeRef = useRef({ width: 0, height: 0 });
  const transformRef = useRef<ViewTransform>({
    scale: 1,
    offsetX: 0,
    offsetY: 0,
    rotation: 0,
  });
  const inverseMatrixRef = useRef<DOMMatrix | null>(null);
  const dragRef = useRef<DragState | null>(null);
  const draggedClickRef = useRef(false);
  const zoomLabelRef = useRef<HTMLSpanElement>(null);
  const [imageError, setImageError] = useState(false);

  const propsRef = useRef({
    page,
    activeBlockId,
    onSelectBlock,
  });
  propsRef.current = { page, activeBlockId, onSelectBlock };

  const scheduleRender = useCallback(() => {
    if (frameRef.current !== null) return;
    frameRef.current = window.requestAnimationFrame(() => {
      frameRef.current = null;
      drawRef.current();
    });
  }, []);

  const fitToContainer = useCallback(() => {
    const { width, height } = viewportSizeRef.current;
    const { page: currentPage } = propsRef.current;
    if (!width || !height || !currentPage.width || !currentPage.height) return;

    const rotation = transformRef.current.rotation;
    const isSideways = rotation === 90 || rotation === 270;
    const imageWidth = isSideways ? currentPage.height : currentPage.width;
    const imageHeight = isSideways ? currentPage.width : currentPage.height;
    const availableWidth = Math.max(width - 56, 1);
    const availableHeight = Math.max(height - 86, 1);

    transformRef.current.scale = Math.min(
      availableWidth / imageWidth,
      availableHeight / imageHeight,
      MAX_SCALE,
    );
    transformRef.current.offsetX = 0;
    transformRef.current.offsetY = 0;
    scheduleRender();
  }, [scheduleRender]);

  drawRef.current = () => {
    const canvas = canvasRef.current;
    const { width, height } = viewportSizeRef.current;
    if (!canvas || !width || !height) return;

    const context = canvas.getContext("2d");
    if (!context) return;

    const pixelRatio = devicePixelRatioRef.current;
    context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
    context.clearRect(0, 0, width, height);
    context.fillStyle = "#100d17";
    context.fillRect(0, 0, width, height);

    if (zoomLabelRef.current) {
      zoomLabelRef.current.textContent = `${Math.round(transformRef.current.scale * 100)}%`;
    }

    const image = imageRef.current;
    if (!image) {
      inverseMatrixRef.current = null;
      return;
    }

    const { page: currentPage, activeBlockId: selectedId } = propsRef.current;
    const { scale, offsetX, offsetY, rotation } = transformRef.current;
    context.save();
    context.translate(width / 2 + offsetX, height / 2 + offsetY);
    context.scale(scale, scale);
    context.rotate((rotation * Math.PI) / 180);
    context.translate(-currentPage.width / 2, -currentPage.height / 2);
    inverseMatrixRef.current = context.getTransform().inverse();

    context.drawImage(image, 0, 0, currentPage.width, currentPage.height);

    for (const block of currentPage.blocks) {
      const [ymin, xmin, ymax, xmax] = block.bbox;
      const x = (xmin / 1000) * currentPage.width;
      const y = (ymin / 1000) * currentPage.height;
      const blockWidth = ((xmax - xmin) / 1000) * currentPage.width;
      const blockHeight = ((ymax - ymin) / 1000) * currentPage.height;
      const isSelected = block.id === selectedId;
      const colors = BLOCK_COLORS[block.block_type];

      context.fillStyle = colors.fill;
      context.strokeStyle = isSelected ? "#d7c6ff" : colors.stroke;
      context.lineWidth = (isSelected ? 2.5 : 1.5) / scale;
      context.fillRect(x, y, blockWidth, blockHeight);
      context.strokeRect(x, y, blockWidth, blockHeight);

      if (isSelected) {
        context.shadowColor = "rgba(190, 168, 255, 0.8)";
        context.shadowBlur = 12 / scale;
        context.strokeRect(x, y, blockWidth, blockHeight);
        context.shadowBlur = 0;
      }
    }
    context.restore();
  };

  useEffect(() => {
    const viewport = viewportRef.current;
    const canvas = canvasRef.current;
    if (!viewport || !canvas) return;

    const resizeCanvas = () => {
      const rect = viewport.getBoundingClientRect();
      const pixelRatio = window.devicePixelRatio || 1;
      const width = Math.max(rect.width, 1);
      const height = Math.max(rect.height, 1);

      viewportSizeRef.current = { width, height };
      devicePixelRatioRef.current = pixelRatio;
      const backingWidth = Math.round(width * pixelRatio);
      const backingHeight = Math.round(height * pixelRatio);
      if (canvas.width !== backingWidth) canvas.width = backingWidth;
      if (canvas.height !== backingHeight) canvas.height = backingHeight;
      fitToContainer();
    };

    const observer = new ResizeObserver(resizeCanvas);
    observer.observe(viewport);
    resizeCanvas();
    return () => observer.disconnect();
  }, [fitToContainer]);

  useEffect(() => {
    let cancelled = false;
    imageRef.current = null;
    scheduleRender();
    const image = new Image();
    image.onload = () => {
      if (cancelled) return;
      imageRef.current = image;
      setImageError(false);
      fitToContainer();
    };
    image.onerror = () => {
      if (cancelled) return;
      imageRef.current = null;
      setImageError(true);
      scheduleRender();
    };
    image.src = page.image_url;

    return () => {
      cancelled = true;
      image.onload = null;
      image.onerror = null;
      imageRef.current = null;
    };
  }, [page.id, page.image_url, fitToContainer, scheduleRender]);

  useEffect(() => {
    scheduleRender();
  }, [activeBlockId, page, scheduleRender]);

  useEffect(
    () => () => {
      if (frameRef.current !== null) {
        window.cancelAnimationFrame(frameRef.current);
        frameRef.current = null;
      }
    },
    [],
  );

  const updateScale = useCallback((factor: number, anchorX?: number, anchorY?: number) => {
    const transform = transformRef.current;
    const previousScale = transform.scale;
    const nextScale = Math.min(MAX_SCALE, Math.max(MIN_SCALE, previousScale * factor));
    const ratio = nextScale / previousScale;
    const { width, height } = viewportSizeRef.current;

    if (anchorX !== undefined && anchorY !== undefined) {
      const relativeX = anchorX - width / 2;
      const relativeY = anchorY - height / 2;
      transform.offsetX =
        relativeX - (relativeX - transform.offsetX) * ratio;
      transform.offsetY =
        relativeY - (relativeY - transform.offsetY) * ratio;
    }

    transform.scale = nextScale;
    scheduleRender();
  }, [scheduleRender]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const handleWheel = (event: globalThis.WheelEvent) => {
      event.preventDefault();
      const rect = canvas.getBoundingClientRect();
      updateScale(
        Math.exp(-event.deltaY * 0.0012),
        event.clientX - rect.left,
        event.clientY - rect.top,
      );
    };

    canvas.addEventListener("wheel", handleWheel, { passive: false });
    return () => canvas.removeEventListener("wheel", handleWheel);
  }, [updateScale]);

  const handlePointerDown = (event: PointerEvent<HTMLCanvasElement>) => {
    if (event.button !== 0) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    dragRef.current = {
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      offsetX: transformRef.current.offsetX,
      offsetY: transformRef.current.offsetY,
      moved: false,
    };
    event.currentTarget.style.cursor = "grabbing";
  };

  const handlePointerMove = (event: PointerEvent<HTMLCanvasElement>) => {
    const drag = dragRef.current;
    if (!drag || drag.pointerId !== event.pointerId) return;

    const deltaX = event.clientX - drag.startX;
    const deltaY = event.clientY - drag.startY;
    if (Math.abs(deltaX) + Math.abs(deltaY) > 3) drag.moved = true;
    transformRef.current.offsetX = drag.offsetX + deltaX;
    transformRef.current.offsetY = drag.offsetY + deltaY;
    scheduleRender();
  };

  const handlePointerUp = (event: PointerEvent<HTMLCanvasElement>) => {
    if (dragRef.current?.pointerId !== event.pointerId) return;
    draggedClickRef.current = dragRef.current.moved;
    dragRef.current = null;
    event.currentTarget.style.cursor = "grab";
  };

  const handleCanvasClick = (event: MouseEvent<HTMLCanvasElement>) => {
    if (draggedClickRef.current) {
      draggedClickRef.current = false;
      return;
    }

    const inverse = inverseMatrixRef.current;
    if (!inverse) return;
    const rect = event.currentTarget.getBoundingClientRect();
    const point = new DOMPoint(
      (event.clientX - rect.left) * devicePixelRatioRef.current,
      (event.clientY - rect.top) * devicePixelRatioRef.current,
    ).matrixTransform(inverse);
    const blocks = [...propsRef.current.page.blocks].sort(
      (left, right) => right.order_index - left.order_index,
    );
    const selected = blocks.find((block) => {
      const [ymin, xmin, ymax, xmax] = block.bbox;
      const xMin = (xmin / 1000) * propsRef.current.page.width;
      const yMin = (ymin / 1000) * propsRef.current.page.height;
      const xMax = (xmax / 1000) * propsRef.current.page.width;
      const yMax = (ymax / 1000) * propsRef.current.page.height;
      return point.x >= xMin && point.x <= xMax && point.y >= yMin && point.y <= yMax;
    });
    propsRef.current.onSelectBlock(selected?.id ?? null);
  };

  const rotatePage = () => {
    const currentRotation = transformRef.current.rotation;
    transformRef.current.rotation = ((currentRotation + 90) % 360) as Rotation;
    fitToContainer();
  };

  return (
    <section className="canvas-pane" aria-label="Document page viewer">
      <div className="canvas-viewport" ref={viewportRef}>
        <canvas
          aria-label={`Page ${currentPage} of ${totalPages}`}
          className="document-canvas"
          onClick={handleCanvasClick}
          onPointerCancel={handlePointerUp}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          ref={canvasRef}
          role="img"
        />
        <div
          aria-hidden="true"
          className="thumbnail-hotspot"
          onMouseEnter={onThumbnailTriggerEnter}
          onMouseLeave={onThumbnailTriggerLeave}
        />
        {imageError && (
          <div className="canvas-image-error" role="alert">
            <Icon name="file" />
            <span>Could not load this page image.</span>
          </div>
        )}
        <div className="canvas-toolbar" role="toolbar" aria-label="Document controls">
          <button
            aria-label="Previous page"
            className="canvas-control"
            disabled={currentPage <= 1}
            onClick={() => onPageChange(currentPage - 1)}
            type="button"
          >
            <Icon name="chevron-left" />
          </button>
          <button
            aria-label={`Page ${currentPage} of ${totalPages}; hover to show thumbnails`}
            aria-haspopup="true"
            className="page-indicator"
            onClick={onThumbnailTriggerEnter}
            onMouseEnter={onThumbnailTriggerEnter}
            onMouseLeave={onThumbnailTriggerLeave}
            type="button"
          >
            <span>Page</span>
            <strong>{currentPage}</strong>
            <span className="page-indicator-total">/ {totalPages}</span>
            <Icon name="chevron-down" />
          </button>
          <button
            aria-label="Next page"
            className="canvas-control"
            disabled={currentPage >= totalPages}
            onClick={() => onPageChange(currentPage + 1)}
            type="button"
          >
            <Icon name="chevron-right" />
          </button>
          <span className="toolbar-separator" />
          <button
            aria-label="Zoom out"
            className="canvas-control"
            onClick={() => updateScale(1 / 1.2)}
            type="button"
          >
            <Icon name="minus" />
          </button>
          <span className="zoom-value" ref={zoomLabelRef}>
            100%
          </span>
          <button
            aria-label="Zoom in"
            className="canvas-control"
            onClick={() => updateScale(1.2)}
            type="button"
          >
            <Icon name="plus" />
          </button>
          <span className="toolbar-separator" />
          <button
            aria-label="Fit page to view"
            className="canvas-text-control"
            onClick={fitToContainer}
            title="Fit"
            type="button"
          >
            <Icon name="maximize" />
            Fit
          </button>
          <button
            aria-label="Rotate 90 degrees"
            className="canvas-text-control"
            onClick={rotatePage}
            title="Rotate 90°"
            type="button"
          >
            <Icon name="rotate" />
            Rotate 90°
          </button>
        </div>
      </div>
    </section>
  );
}
