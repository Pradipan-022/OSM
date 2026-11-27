import { FormEvent, useCallback, useEffect, useState } from "react";

import { api } from "./api";
import {
  adminVariantOptions,
  AssessmentWorkspace,
} from "./AssessmentWorkspace";
import { AnswerEvaluationWorkspace } from "./AnswerEvaluationWorkspace";
import type {
  Assignment,
  EvaluatorInvite,
  MyAssignment,
  OrganizationProfile,
  Subject,
  User,
} from "./types";

type AdminTab =
  | "overview"
  | "profile"
  | "subjects"
  | "evaluators"
  | "assignments"
  | "model-answers"
  | "answer-evaluation";
type Mutation = <T>(
  operation: () => Promise<T>,
  successMessage: string,
) => Promise<T | undefined>;

const adminTabs: { id: AdminTab; label: string; icon: string }[] = [
  { id: "overview", label: "Overview", icon: "⌂" },
  { id: "profile", label: "Organization profile", icon: "▤" },
  { id: "subjects", label: "Subjects & variants", icon: "▧" },
  { id: "evaluators", label: "Evaluators", icon: "♙" },
  { id: "assignments", label: "Assignments", icon: "⇄" },
  { id: "model-answers", label: "Model answers", icon: "✦" },
  { id: "answer-evaluation", label: "Answer evaluation", icon: "▤" },
];

function AppHeader({ user, onSignOut }: { user: User; onSignOut: () => void }) {
  return (
    <header className="workspace-header">
      <a className="wordmark dark" href="/" aria-label="OSM home">
        <span className="wordmark-icon" aria-hidden="true"><span /><span /><span /></span>
        <span>OSM</span>
      </a>
      <div className="header-user">
        <span className="avatar">{user.role === "admin" ? "A" : "E"}</span>
        <span className="header-email">{user.email}</span>
        <button type="button" className="signout-button" onClick={onSignOut}>Sign out</button>
      </div>
    </header>
  );
}

function useAdminData() {
  const [profile, setProfile] = useState<OrganizationProfile | null>(null);
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [evaluators, setEvaluators] = useState<User[]>([]);
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [nextProfile, nextSubjects, nextEvaluators, nextAssignments] =
        await Promise.all([
          api<OrganizationProfile | null>("/api/admin/profile"),
          api<Subject[]>("/api/admin/subjects"),
          api<User[]>("/api/admin/evaluators"),
          api<Assignment[]>("/api/admin/assignments"),
        ]);
      setProfile(nextProfile);
      setSubjects(nextSubjects);
      setEvaluators(nextEvaluators);
      setAssignments(nextAssignments);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load workspace data.");
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const mutate: Mutation = async (operation, successMessage) => {
    setError("");
    setNotice("");
    try {
      const result = await operation();
      setNotice(successMessage);
      await refresh();
      return result;
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to complete that action.");
      return undefined;
    }
  };

  return {
    profile,
    subjects,
    evaluators,
    assignments,
    error,
    notice,
    refresh,
    mutate,
  };
}

export function AdminWorkspace({
  user,
  onSignOut,
}: {
  user: User;
  onSignOut: () => void;
}) {
  const [tab, setTab] = useState<AdminTab>("overview");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const data = useAdminData();
  const selectedTab = adminTabs.find((item) => item.id === tab)!;

  return (
    <main className="workspace-page">
      <AppHeader user={user} onSignOut={onSignOut} />
      <div className={`workspace-layout ${sidebarCollapsed ? "sidebar-collapsed" : ""}`}>
        <aside className="workspace-sidebar">
          <div className="sidebar-topbar">
            <p className="sidebar-caption">WORKSPACE</p>
            <button
              type="button"
              className="sidebar-toggle"
              aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              aria-expanded={!sidebarCollapsed}
              aria-controls="admin-sidebar-navigation"
              onClick={() => setSidebarCollapsed((collapsed) => !collapsed)}
            >
              <span aria-hidden="true">{sidebarCollapsed ? "›" : "‹"}</span>
            </button>
          </div>
          <nav id="admin-sidebar-navigation" aria-label="Administrator sections">
            {adminTabs.map((item) => (
              <button
                type="button"
                key={item.id}
                className={`sidebar-link ${tab === item.id ? "selected" : ""}`}
                aria-label={item.label}
                title={item.label}
                onClick={() => setTab(item.id)}
              >
                <span className="sidebar-icon" aria-hidden="true">{item.icon}</span>
                <span className="sidebar-label">{item.label}</span>
              </button>
            ))}
          </nav>
          <div className="sidebar-footer">
            <span className="sidebar-status-dot" />
            Prototype workspace
          </div>
        </aside>

        <section className="workspace-main">
          <div className="profile-strip">
            <div className="profile-strip-copy">
              <span className="profile-strip-icon" aria-hidden="true">▤</span>
              <div>
                <span className="profile-strip-label">ORGANIZATION PROFILE</span>
                <strong>{data.profile?.name ?? "Not configured yet"}</strong>
              </div>
            </div>
            <button type="button" className="quiet-button" onClick={() => setTab("profile")}>
              {data.profile ? "Edit profile" : "Configure profile"}
              <span aria-hidden="true">→</span>
            </button>
          </div>

          <div className="workspace-page-heading">
            <div>
              <p className="eyebrow">ADMINISTRATION</p>
              <h1>{selectedTab.label}</h1>
              <p>{tabDescription(tab)}</p>
            </div>
            <span className="role-pill">Administrator</span>
          </div>

          {data.error && <p className="workspace-alert error" role="alert">{data.error}</p>}
          {data.notice && <p className="workspace-alert success" role="status">{data.notice}</p>}

          {tab === "overview" && (
            <OverviewPanel
              profile={data.profile}
              subjects={data.subjects.length}
              evaluators={data.evaluators.filter((item) => item.is_active).length}
              assignments={data.assignments.length}
              onNavigate={setTab}
            />
          )}
          {tab === "profile" && (
            <ProfilePanel
              profile={data.profile}
              onSave={(name) =>
                data.mutate(
                  () => api("/api/admin/profile", { method: "PUT", body: JSON.stringify({ name }) }),
                  "Organization profile saved.",
                )
              }
            />
          )}
          {tab === "subjects" && (
            <SubjectsPanel
              subjects={data.subjects}
              onCreate={(name, variants) =>
                data.mutate(
                  () => api("/api/admin/subjects", { method: "POST", body: JSON.stringify({ name, variants }) }),
                  "Subject created.",
                )
              }
              onAddVariant={(subjectId, code) =>
                data.mutate(
                  () => api(`/api/admin/subjects/${subjectId}/variants`, { method: "POST", body: JSON.stringify({ code }) }),
                  "Variant added.",
                )
              }
              onDeleteVariant={(variantId) =>
                data.mutate(
                  () => api(`/api/admin/variants/${variantId}`, { method: "DELETE" }),
                  "Variant removed.",
                )
              }
              onDeleteSubject={(subjectId) =>
                data.mutate(
                  () => api(`/api/admin/subjects/${subjectId}`, { method: "DELETE" }),
                  "Subject removed.",
                )
              }
            />
          )}
          {tab === "evaluators" && (
            <EvaluatorsPanel
              evaluators={data.evaluators}
              onAdd={(email) =>
                data.mutate(
                  () => api<EvaluatorInvite>("/api/admin/evaluators", { method: "POST", body: JSON.stringify({ email }) }),
                  "Evaluator access updated.",
                )
              }
              onDeactivate={(email) =>
                data.mutate(
                  () => api(`/api/admin/evaluators/${encodeURIComponent(email)}`, { method: "DELETE" }),
                  "Evaluator deactivated. Assignments and history are preserved.",
                )
              }
            />
          )}
          {tab === "assignments" && (
            <AssignmentsPanel
              subjects={data.subjects}
              evaluators={data.evaluators}
              assignments={data.assignments}
              onAssign={(evaluatorEmail, variantId) =>
                data.mutate(
                  () => api("/api/admin/assignments", { method: "POST", body: JSON.stringify({ evaluator_email: evaluatorEmail, variant_id: variantId }) }),
                  "Evaluator assigned.",
                )
              }
              onRemove={(id) =>
                data.mutate(
                  () => api(`/api/admin/assignments/${id}`, { method: "DELETE" }),
                  "Assignment removed.",
                )
              }
            />
          )}
          {tab === "model-answers" && (
            <AssessmentWorkspace
              variants={adminVariantOptions(data.subjects)}
              canPublish
              canDelete
            />
          )}
          {tab === "answer-evaluation" && <AnswerEvaluationWorkspace />}
        </section>
      </div>
    </main>
  );
}

function tabDescription(tab: AdminTab): string {
  const descriptions: Record<AdminTab, string> = {
    overview: "A starting point for your OSM workspace.",
    profile: "Set the school or university name shown in this workspace.",
    subjects: "Create subjects and manage the paper variants evaluators will review.",
    evaluators: "Invite evaluators and manage their access.",
    assignments: "Assign subject variants to one or more evaluators.",
    "model-answers": "Generate, review, and publish model answers for assessment papers.",
    "answer-evaluation": "Extract answer-script text and approve the reviewed transcription.",
  };
  return descriptions[tab];
}

function OverviewPanel({
  profile,
  subjects,
  evaluators,
  assignments,
  onNavigate,
}: {
  profile: OrganizationProfile | null;
  subjects: number;
  evaluators: number;
  assignments: number;
  onNavigate: (tab: AdminTab) => void;
}) {
  return (
    <div className="workspace-stack">
      <section className="welcome-panel">
        <span className="welcome-mark">✦</span>
        <div>
          <p className="eyebrow">YOUR WORKSPACE</p>
          <h2>Welcome to OSM</h2>
          <p>Set up an organization profile, add subjects and variants, then assign evaluators.</p>
        </div>
        <button type="button" className="primary-button" onClick={() => onNavigate(profile ? "subjects" : "profile")}>
          {profile ? "Set up subjects" : "Configure profile"} <span aria-hidden="true">→</span>
        </button>
      </section>
      <div className="workspace-metrics">
        <Metric label="Subjects" value={subjects} />
        <Metric label="Active evaluators" value={evaluators} />
        <Metric label="Assignments" value={assignments} />
      </div>
      <section className="panel next-steps-panel">
        <div className="list-heading">
          <div><h2>Workspace setup</h2><p>Configure your evaluation structure.</p></div>
        </div>
        <div className="setup-steps">
          <SetupStep complete={Boolean(profile)} label="Organization profile" action={() => onNavigate("profile")} />
          <SetupStep complete={subjects > 0} label="Subjects and variants" action={() => onNavigate("subjects")} />
          <SetupStep complete={evaluators > 0} label="Invite evaluators" action={() => onNavigate("evaluators")} />
          <SetupStep complete={assignments > 0} label="Assign variants" action={() => onNavigate("assignments")} />
        </div>
      </section>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: number }) {
  return (
    <div className="metric-card">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function SetupStep({
  complete,
  label,
  action,
}: {
  complete: boolean;
  label: string;
  action: () => void;
}) {
  return (
    <button type="button" className="setup-step" onClick={action}>
      <span className={`setup-step-check ${complete ? "complete" : ""}`}>{complete ? "✓" : "·"}</span>
      <span>{label}</span>
      <span className="setup-step-arrow">→</span>
    </button>
  );
}

function ProfilePanel({
  profile,
  onSave,
}: {
  profile: OrganizationProfile | null;
  onSave: (name: string) => void;
}) {
  const [name, setName] = useState(profile?.name ?? "");

  useEffect(() => {
    setName(profile?.name ?? "");
  }, [profile]);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onSave(name.trim());
  }

  return (
    <section className="panel form-panel-content">
      <div className="panel-heading">
        <div className="panel-icon">▤</div>
        <div><h2>Organization details</h2><p>This profile is shared across the OSM workspace.</p></div>
      </div>
      <form className="workspace-form" onSubmit={submit}>
        <label htmlFor="organization-name">School or university name</label>
        <input id="organization-name" value={name} onChange={(event) => setName(event.target.value)} placeholder="Enter organization name" maxLength={200} required />
        <div className="form-actions">
          <span className="field-note">You can update this later.</span>
          <button type="submit" className="primary-button">Save profile <span aria-hidden="true">→</span></button>
        </div>
      </form>
    </section>
  );
}

function SubjectsPanel({
  subjects,
  onCreate,
  onAddVariant,
  onDeleteVariant,
  onDeleteSubject,
}: {
  subjects: Subject[];
  onCreate: (name: string, variants: string[]) => void;
  onAddVariant: (subjectId: number, code: string) => void;
  onDeleteVariant: (variantId: number) => void;
  onDeleteSubject: (subjectId: number) => void;
}) {
  const [name, setName] = useState("");
  const [variants, setVariants] = useState("A, B, C, D");

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const codes = variants.split(",").map((code) => code.trim()).filter(Boolean);
    onCreate(name.trim(), codes);
    setName("");
  }

  return (
    <div className="workspace-stack">
      <section className="panel">
        <div className="panel-heading">
          <div className="panel-icon">＋</div>
          <div><h2>Add a subject</h2><p>Set up its variants, such as A, B, C, and D.</p></div>
        </div>
        <form className="workspace-form compact-form" onSubmit={submit}>
          <div className="form-grid">
            <div><label htmlFor="subject-name">Subject name</label><input id="subject-name" value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. Mathematics" maxLength={120} required /></div>
            <div><label htmlFor="subject-variants">Variants</label><input id="subject-variants" value={variants} onChange={(event) => setVariants(event.target.value)} placeholder="A, B, C, D" required /></div>
          </div>
          <div className="form-actions"><span className="field-note">Separate variants with commas.</span><button type="submit" className="primary-button">Add subject <span aria-hidden="true">→</span></button></div>
        </form>
      </section>
      <section className="panel">
        <div className="list-heading"><div><h2>Subjects</h2><p>{subjects.length} configured</p></div><span className="count-badge">{subjects.length}</span></div>
        {subjects.length === 0 ? <EmptyState title="No subjects yet" detail="Add a subject and its paper variants to get started." /> : (
          <div className="subject-list">
            {subjects.map((subject) => (
              <SubjectItem
                key={subject.id}
                subject={subject}
                onAddVariant={onAddVariant}
                onDeleteVariant={onDeleteVariant}
                onDeleteSubject={onDeleteSubject}
              />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

function SubjectItem({
  subject,
  onAddVariant,
  onDeleteVariant,
  onDeleteSubject,
}: {
  subject: Subject;
  onAddVariant: (subjectId: number, code: string) => void;
  onDeleteVariant: (variantId: number) => void;
  onDeleteSubject: (subjectId: number) => void;
}) {
  const [code, setCode] = useState("");

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onAddVariant(subject.id, code.trim());
    setCode("");
  }

  return (
    <div className="subject-row">
      <div className="subject-row-heading">
        <strong>{subject.name}</strong>
        <button type="button" className="danger-link" onClick={() => onDeleteSubject(subject.id)}>Remove subject</button>
      </div>
      <div className="variant-list">
        {subject.variants.map((variant) => (
          <span className="variant-chip" key={variant.id}>
            {variant.code}
            <button type="button" aria-label={`Remove variant ${variant.code}`} onClick={() => onDeleteVariant(variant.id)}>×</button>
          </span>
        ))}
        <form className="inline-add-variant" onSubmit={submit}>
          <input aria-label={`New ${subject.name} variant`} value={code} onChange={(event) => setCode(event.target.value)} placeholder="Add variant" maxLength={32} required />
          <button type="submit" aria-label="Add variant">＋</button>
        </form>
      </div>
    </div>
  );
}

function EvaluatorsPanel({
  evaluators,
  onAdd,
  onDeactivate,
}: {
  evaluators: User[];
  onAdd: (email: string) => Promise<EvaluatorInvite | undefined>;
  onDeactivate: (email: string) => void;
}) {
  const [email, setEmail] = useState("");
  const [invite, setInvite] = useState<EvaluatorInvite | null>(null);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setInvite(null);
    void onAdd(email.trim()).then((created) => {
      if (created) {
        setInvite(created);
        setEmail("");
      }
    });
  }

  return (
    <div className="workspace-stack">
      <section className="panel">
        <div className="panel-heading">
          <div className="panel-icon">＋</div>
          <div><h2>Add an evaluator</h2><p>New evaluators set their password using a one-time invitation code.</p></div>
        </div>
        <form className="invite-form" onSubmit={submit}>
          <label htmlFor="workspace-evaluator-email">Evaluator email</label>
          <div className="invite-controls">
            <input id="workspace-evaluator-email" type="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="evaluator@example.com" required />
            <button className="primary-button" type="submit">Add evaluator <span aria-hidden="true">→</span></button>
          </div>
        </form>
        {invite?.setup_code && (
          <div className="invite-success">
            <strong>Share the setup code with {invite.email}</strong>
            <p>This code is shown only once and can be used to set a password.</p>
            <code>{invite.setup_code}</code>
          </div>
        )}
      </section>
      <section className="panel">
        <div className="list-heading"><div><h2>Evaluator accounts</h2><p>{evaluators.filter((item) => item.is_active).length} active · {evaluators.length} total</p></div><span className="count-badge">{evaluators.length}</span></div>
        {evaluators.length === 0 ? <EmptyState title="No evaluators yet" detail="Add evaluator accounts to assign subjects and variants." /> : (
          <ul className="evaluator-list">
            {evaluators.map((evaluator) => (
              <li key={evaluator.email}>
                <span className="evaluator-avatar">{evaluator.email.slice(0, 1).toUpperCase()}</span>
                <div className="evaluator-name"><span>{evaluator.email}</span><small>{evaluator.password_set ? "Password set" : "Setup pending"}</small></div>
                <span className={`status-pill ${evaluator.is_active ? "active" : "inactive"}`}>{evaluator.is_active ? "Active" : "Inactive"}</span>
                <button
                  type="button"
                  className={evaluator.is_active ? "danger-link" : "text-button"}
                  onClick={() => {
                    if (evaluator.is_active) onDeactivate(evaluator.email);
                    else void onAdd(evaluator.email);
                  }}
                >
                  {evaluator.is_active ? "Remove" : "Reactivate"}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function AssignmentsPanel({
  subjects,
  evaluators,
  assignments,
  onAssign,
  onRemove,
}: {
  subjects: Subject[];
  evaluators: User[];
  assignments: Assignment[];
  onAssign: (evaluatorEmail: string, variantId: number) => void;
  onRemove: (id: number) => void;
}) {
  const activeEvaluators = evaluators.filter((evaluator) => evaluator.is_active);
  const [evaluatorEmail, setEvaluatorEmail] = useState("");
  const [variantId, setVariantId] = useState("");
  const variants = subjects.flatMap((subject) =>
    subject.variants.map((variant) => ({ ...variant, subjectName: subject.name })),
  );

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (evaluatorEmail && variantId) onAssign(evaluatorEmail, Number(variantId));
  }

  return (
    <div className="workspace-stack">
      <section className="panel">
        <div className="panel-heading">
          <div className="panel-icon">⇄</div>
          <div><h2>Assign a subject variant</h2><p>Multiple evaluators can be assigned to the same variant.</p></div>
        </div>
        <form className="workspace-form compact-form" onSubmit={submit}>
          <div className="form-grid">
            <div>
              <label htmlFor="assignment-evaluator">Evaluator</label>
              <select id="assignment-evaluator" value={evaluatorEmail} onChange={(event) => setEvaluatorEmail(event.target.value)} required>
                <option value="">Select an evaluator</option>
                {activeEvaluators.map((evaluator) => <option key={evaluator.email} value={evaluator.email}>{evaluator.email}</option>)}
              </select>
            </div>
            <div>
              <label htmlFor="assignment-variant">Subject · variant</label>
              <select id="assignment-variant" value={variantId} onChange={(event) => setVariantId(event.target.value)} required>
                <option value="">Select a variant</option>
                {variants.map((variant) => <option key={variant.id} value={variant.id}>{variant.subjectName} · {variant.code}</option>)}
              </select>
            </div>
          </div>
          <div className="form-actions"><span className="field-note">Inactive evaluators retain their assignment history.</span><button className="primary-button" type="submit" disabled={!activeEvaluators.length || !variants.length}>Assign evaluator <span aria-hidden="true">→</span></button></div>
        </form>
      </section>
      <section className="panel">
        <div className="list-heading"><div><h2>Current assignments</h2><p>{assignments.length} subject variant assignments</p></div><span className="count-badge">{assignments.length}</span></div>
        {assignments.length === 0 ? <EmptyState title="No assignments yet" detail="Create subjects, variants, and evaluators before assigning work." /> : (
          <ul className="evaluator-list assignment-list">
            {assignments.map((assignment) => (
              <li key={assignment.id}>
                <span className="evaluator-avatar">⇄</span>
                <div className="assignment-summary">
                  <strong>{assignment.subject_name} <span>·</span> Variant {assignment.variant_code}</strong>
                  <small>{assignment.evaluator_email}</small>
                </div>
                <span className={`status-pill ${assignment.evaluator_active ? "active" : "inactive"}`}>{assignment.evaluator_active ? "Active" : "Evaluator inactive"}</span>
                <button type="button" className="danger-link" onClick={() => onRemove(assignment.id)}>Remove</button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function EmptyState({ title, detail }: { title: string; detail: string }) {
  return <div className="empty-state"><span className="empty-icon">◎</span><strong>{title}</strong><span>{detail}</span></div>;
}

export function EvaluatorWorkspace({
  user,
  onSignOut,
}: {
  user: User;
  onSignOut: () => void;
}) {
  const [tab, setTab] = useState<"overview" | "assignments" | "model-answers">("overview");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [assignments, setAssignments] = useState<MyAssignment[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api<MyAssignment[]>("/api/evaluators/assignments")
      .then(setAssignments)
      .catch((reason: unknown) => {
        setError(reason instanceof Error ? reason.message : "Unable to load assignments.");
      });
  }, []);

  return (
    <main className="workspace-page">
      <AppHeader user={user} onSignOut={onSignOut} />
      <div className={`workspace-layout ${sidebarCollapsed ? "sidebar-collapsed" : ""}`}>
        <aside className="workspace-sidebar">
          <div className="sidebar-topbar">
            <p className="sidebar-caption">EVALUATOR</p>
            <button
              type="button"
              className="sidebar-toggle"
              aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              aria-expanded={!sidebarCollapsed}
              aria-controls="evaluator-sidebar-navigation"
              onClick={() => setSidebarCollapsed((collapsed) => !collapsed)}
            >
              <span aria-hidden="true">{sidebarCollapsed ? "›" : "‹"}</span>
            </button>
          </div>
          <nav id="evaluator-sidebar-navigation" aria-label="Evaluator sections">
            <button type="button" className={`sidebar-link ${tab === "overview" ? "selected" : ""}`} aria-label="Overview" title="Overview" onClick={() => setTab("overview")}><span className="sidebar-icon" aria-hidden="true">⌂</span><span className="sidebar-label">Overview</span></button>
            <button type="button" className={`sidebar-link ${tab === "assignments" ? "selected" : ""}`} aria-label="My assignments" title="My assignments" onClick={() => setTab("assignments")}><span className="sidebar-icon" aria-hidden="true">⇄</span><span className="sidebar-label">My assignments</span><span className="nav-count">{assignments.length}</span></button>
            <button type="button" className={`sidebar-link ${tab === "model-answers" ? "selected" : ""}`} aria-label="Model answers" title="Model answers" onClick={() => setTab("model-answers")}><span className="sidebar-icon" aria-hidden="true">✦</span><span className="sidebar-label">Model answers</span></button>
          </nav>
          <div className="sidebar-footer"><span className="sidebar-status-dot" />Evaluator workspace</div>
        </aside>
        <section className="workspace-main">
          <div className="profile-strip evaluator-strip">
            <div className="profile-strip-copy"><span className="profile-strip-icon">⇄</span><div><span className="profile-strip-label">ASSIGNED WORK</span><strong>{assignments.length} subject variants</strong></div></div>
            <button type="button" className="quiet-button" onClick={() => setTab("assignments")}>View assignments <span aria-hidden="true">→</span></button>
          </div>
          <div className="workspace-page-heading"><div><p className="eyebrow">EVALUATOR WORKSPACE</p><h1>{tab === "overview" ? "Overview" : tab === "assignments" ? "My assignments" : "Model answers"}</h1><p>{tab === "overview" ? "Your assigned work and updates will appear here." : tab === "assignments" ? "Subject variants assigned to you by the administrator." : "Generate and review model answers for your assigned variants."}</p></div><span className="role-pill">Evaluator</span></div>
          {error && <p className="workspace-alert error" role="alert">{error}</p>}
          {tab === "overview" ? (
            <section className="welcome-panel evaluator-welcome">
              <span className="welcome-mark">✦</span>
              <div><p className="eyebrow">WELCOME</p><h2>Welcome to OSM</h2><p>Your workspace is ready. This overview will grow as evaluation tools are added.</p></div>
            </section>
          ) : tab === "assignments" && assignments.length === 0 ? (
            <section className="panel"><EmptyState title="No assignments yet" detail="Your administrator will assign subject variants to you here." /></section>
          ) : tab === "assignments" ? (
            <section className="panel"><div className="list-heading"><div><h2>Assigned subject variants</h2><p>{assignments.length} assignments</p></div></div><ul className="evaluator-list">{assignments.map((assignment) => <li key={assignment.id}><span className="evaluator-avatar">▧</span><div className="assignment-summary"><strong>{assignment.subject_name} <span>·</span> Variant {assignment.variant_code}</strong><small>Assigned to your account</small></div><span className="status-pill active">Assigned</span></li>)}</ul></section>
          ) : (
            <AssessmentWorkspace
              variants={assignments.map((assignment) => ({
                id: assignment.variant_id,
                label: `${assignment.subject_name} · Variant ${assignment.variant_code}`,
              }))}
              canPublish={false}
              canDelete={false}
            />
          )}
        </section>
      </div>
    </main>
  );
}
