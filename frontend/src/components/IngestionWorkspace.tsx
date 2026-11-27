import { useRef, useState } from "react";
import type { ChangeEvent, DragEvent } from "react";
import Icon from "./Icon";

export default function IngestionWorkspace() {
  const inputRef = useRef<HTMLInputElement>(null);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [isDragging, setIsDragging] = useState(false);

  const acceptFiles = (files: FileList | null) => {
    if (files) setSelectedFiles(Array.from(files));
  };

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    acceptFiles(event.target.files);
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    acceptFiles(event.dataTransfer.files);
  };

  return (
    <div className="workspace-content" id="answer-sheet-ingestion">
      <div className="page-heading">
        <div>
          <div className="eyebrow">
            <span className="eyebrow-dot" />
            YOUR WORKSPACE
          </div>
          <h1>Answer sheet ingestion</h1>
          <p className="page-subtitle">
            Bring student work into your marking workflow, all in one place.
          </p>
        </div>
        <div className="preview-badge">
          <span className="preview-badge-dot" />
          Workspace preview
        </div>
      </div>

      <section className="ingestion-layout" aria-label="Answer sheet upload">
        <div className="glass-panel upload-panel">
          <div className="panel-heading">
            <div className="panel-heading-copy">
              <span className="panel-kicker">GET STARTED</span>
              <h2>Start with your answer sheets</h2>
              <p>Add scanned scripts to begin your marking workflow.</p>
            </div>
            <div className="panel-icon">
              <Icon name="layers" />
            </div>
          </div>

          <div
            className={`dropzone${isDragging ? " is-dragging" : ""}`}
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
          >
            <input
              ref={inputRef}
              accept=".pdf,.png,.jpg,.jpeg"
              aria-label="Choose answer sheet files"
              className="file-input"
              multiple
              onChange={handleFileChange}
              type="file"
            />
            <div className="upload-glyph">
              <Icon name="upload" />
              <span className="upload-glyph-sparkle">
                <Icon name="sparkles" />
              </span>
            </div>
            {selectedFiles.length > 0 ? (
              <>
                <h3>{selectedFiles.length} file{selectedFiles.length === 1 ? "" : "s"} selected</h3>
                <p className="dropzone-copy">
                  {selectedFiles.map((file) => file.name).join(", ")}
                </p>
                <button
                  className="text-button"
                  onClick={() => {
                    setSelectedFiles([]);
                    if (inputRef.current) inputRef.current.value = "";
                  }}
                  type="button"
                >
                  Clear selection
                </button>
              </>
            ) : (
              <>
                <h3>Drop your files here</h3>
                <p className="dropzone-copy">
                  or{" "}
                  <button
                    className="inline-button"
                    onClick={() => inputRef.current?.click()}
                    type="button"
                  >
                    browse files
                  </button>{" "}
                  from your computer
                </p>
              </>
            )}
            <div className="file-types">
              <span>PDF</span>
              <span>PNG</span>
              <span>JPG</span>
            </div>
          </div>

          <div className="upload-note">
            <span className="note-icon">
              <Icon name="check" />
            </span>
            <span>
              Your files stay on this device in this preview. Nothing is uploaded.
            </span>
          </div>
        </div>

        <aside className="glass-panel workflow-panel">
          <div className="workflow-heading">
            <div>
              <span className="panel-kicker">THE PROCESS</span>
              <h2>One clear workflow</h2>
            </div>
            <span className="workflow-count">01 / 03</span>
          </div>

          <ol className="workflow-steps">
            <li className="workflow-step is-current">
              <span className="step-marker">
                <Icon name="upload" />
              </span>
              <div>
                <span className="step-title">Bring in scripts</span>
                <span className="step-description">Add answer sheets to your workspace</span>
              </div>
            </li>
            <li className="workflow-step">
              <span className="step-marker">
                <Icon name="file" />
              </span>
              <div>
                <span className="step-title">Organize a batch</span>
                <span className="step-description">Keep submissions grouped and tidy</span>
              </div>
            </li>
            <li className="workflow-step">
              <span className="step-marker">
                <Icon name="sparkles" />
              </span>
              <div>
                <span className="step-title">Continue to marking</span>
                <span className="step-description">Pick up where your review begins</span>
              </div>
            </li>
          </ol>

          <div className="workflow-footnote">
            <span className="footnote-orb">
              <Icon name="sparkles" />
            </span>
            <p>
              Thoughtfully organized, so you can focus on the work that matters.
            </p>
          </div>
        </aside>
      </section>

      <section className="bottom-card">
        <div className="bottom-card-icon">
          <Icon name="folder" />
        </div>
        <div className="bottom-card-copy">
          <h2>A calmer way to handle every script</h2>
          <p>
            This workspace is ready to grow with your marking process. Your
            answer sheet tools will live here.
          </p>
        </div>
        <span className="bottom-card-tag">MADE FOR MARKING</span>
      </section>

      <footer className="page-footer">
        <span>OSM <span className="footer-divider">/</span> On-screen marking, made clearer.</span>
        <span className="footer-status"><span /> Frontend preview</span>
      </footer>
    </div>
  );
}
