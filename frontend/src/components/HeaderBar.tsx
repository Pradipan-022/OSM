import Icon from "./Icon";
import type { DocumentDetail } from "../types/document";

type HeaderBarProps = {
  document: DocumentDetail | null;
  onUploadNew: () => void;
};

export default function HeaderBar({ document, onUploadNew }: HeaderBarProps) {
  return (
    <header className="topbar">
      <div className="topbar-context">
        <span className="topbar-brand-label">OSM</span>
        <span className="topbar-divider" />
        <span className="topbar-current">
          {document ? "Document workspace" : "Answer sheet ingestion"}
        </span>
      </div>

      <div className="topbar-actions">
        {document && (
          <>
            <span className="document-filename" title={document.filename}>
              <Icon name="file" />
              {document.filename}
            </span>
            <button className="upload-new-button" onClick={onUploadNew} type="button">
              <Icon name="upload" />
              Upload New
            </button>
          </>
        )}
        <div className="account-placeholder" aria-label="Account details placeholder">
          <div className="account-avatar">A</div>
          <div className="account-copy">
            <span className="account-name">Account</span>
            <span className="account-caption">Workspace profile</span>
          </div>
          <Icon className="account-chevron" name="chevron-down" />
        </div>
      </div>
    </header>
  );
}
