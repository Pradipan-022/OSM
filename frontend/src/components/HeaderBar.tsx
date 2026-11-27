import Icon from "./Icon";

export default function HeaderBar() {
  return (
    <header className="topbar">
      <div className="topbar-context">
        <span className="topbar-brand-label">OSM</span>
        <span className="topbar-divider" />
        <span className="topbar-current">Answer sheet ingestion</span>
      </div>

      <div className="account-placeholder" aria-label="Account details placeholder">
        <div className="account-avatar">A</div>
        <div className="account-copy">
          <span className="account-name">Account</span>
          <span className="account-caption">Workspace profile</span>
        </div>
        <Icon className="account-chevron" name="chevron-down" />
      </div>
    </header>
  );
}
