import { useState } from "react";
import HeaderBar from "./components/HeaderBar";
import IngestionWorkspace from "./components/IngestionWorkspace";
import Sidebar from "./components/Sidebar";
import type { DocumentDetail } from "./types/document";

export default function App() {
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false);
  const [document, setDocument] = useState<DocumentDetail | null>(null);

  return (
    <div className="app-shell">
      <HeaderBar
        document={document}
        onUploadNew={() => setDocument(null)}
      />
      <div className="app-body">
        <Sidebar
          collapsed={isSidebarCollapsed}
          onToggle={() => setIsSidebarCollapsed((collapsed) => !collapsed)}
        />
        <main className="workspace-main">
          <IngestionWorkspace
            key={document?.id ?? "upload"}
            document={document}
            onDocumentLoaded={(loadedDocument) => {
              setDocument(loadedDocument);
              setIsSidebarCollapsed(true);
            }}
          />
        </main>
      </div>
    </div>
  );
}
