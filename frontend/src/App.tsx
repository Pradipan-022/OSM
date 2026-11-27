import { useState } from "react";
import HeaderBar from "./components/HeaderBar";
import IngestionWorkspace from "./components/IngestionWorkspace";
import Sidebar from "./components/Sidebar";

export default function App() {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

  return (
    <div className={`app-shell${sidebarCollapsed ? " sidebar-is-collapsed" : ""}`}>
      <Sidebar
        collapsed={sidebarCollapsed}
        onToggle={() => setSidebarCollapsed((collapsed) => !collapsed)}
      />
      <div className="app-main">
        <HeaderBar />
        <main className="page-content">
          <IngestionWorkspace />
        </main>
      </div>
    </div>
  );
}
