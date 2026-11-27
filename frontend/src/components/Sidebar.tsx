import Icon from "./Icon";

type SidebarProps = {
  collapsed: boolean;
  onToggle: () => void;
};

export default function Sidebar({ collapsed, onToggle }: SidebarProps) {
  return (
    <aside className={`sidebar${collapsed ? " is-collapsed" : ""}`}>
      <div className="sidebar-brand">
        <div className="brand-mark" aria-hidden="true">
          <span />
          <span />
          <span />
        </div>
        {!collapsed && (
          <div className="brand-copy">
            <span className="brand-name">OSM</span>
            <span className="brand-caption">MARKING STUDIO</span>
          </div>
        )}
        <button
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          aria-expanded={!collapsed}
          className="icon-button sidebar-toggle"
          onClick={onToggle}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          type="button"
        >
          <Icon name={collapsed ? "chevron-right" : "chevron-left"} />
        </button>
      </div>

      <div className="sidebar-section">
        {!collapsed && <span className="section-label">WORKSPACE</span>}
        <a
          aria-current="page"
          className="nav-item is-active"
          href="#answer-sheet-ingestion"
          title={collapsed ? "Answer sheet ingestion" : undefined}
        >
          <span className="nav-icon">
            <Icon name="inbox" />
          </span>
          {!collapsed && <span className="nav-label">Answer sheet ingestion</span>}
          {!collapsed && <span className="nav-indicator" />}
        </a>
      </div>

      <div className="sidebar-footer">
        <div className="sidebar-footmark">OSM</div>
        {!collapsed && (
          <div className="sidebar-footcopy">
            <span>Workspace preview</span>
            <span>Version 0.1</span>
          </div>
        )}
      </div>
    </aside>
  );
}
