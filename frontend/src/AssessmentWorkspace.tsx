import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";

import { api } from "./api";
import { PdfOverlayViewer } from "./PdfOverlayViewer";
import type {
  AnswerItem,
  AnswerSet,
  AssessmentDetail,
  AssessmentSummary,
  RubricCriterion,
  Subject,
} from "./types";

type VariantOption = {
  id: number;
  label: string;
};

type Props = {
  variants: VariantOption[];
  canPublish: boolean;
  canDelete: boolean;
};

type View = "list" | "create" | "detail";

const PAPER_ACCEPT = ".pdf,.png,.jpg,.jpeg,.docx";
const CONTEXT_ACCEPT = ".pdf,.png,.jpg,.jpeg,.docx,.txt";

export function adminVariantOptions(subjects: Subject[]): VariantOption[] {
  return subjects.flatMap((subject) =>
    subject.variants.map((variant) => ({
      id: variant.id,
      label: `${subject.name} · Variant ${variant.code}`,
    })),
  );
}

export function AssessmentWorkspace({ variants, canPublish, canDelete }: Props) {
  const [view, setView] = useState<View>("list");
  const [assessments, setAssessments] = useState<AssessmentSummary[]>([]);
  const [assessment, setAssessment] = useState<AssessmentDetail | null>(null);
  const [selectedSetId, setSelectedSetId] = useState<number | null>(null);
  const [editableItems, setEditableItems] = useState<AnswerItem[]>([]);
  const [selectedItemId, setSelectedItemId] = useState<number | null>(null);
  const [hasChanges, setHasChanges] = useState(false);
  const [title, setTitle] = useState("");
  const [variantId, setVariantId] = useState(variants[0]?.id.toString() ?? "");
  const [questionPaper, setQuestionPaper] = useState<File | null>(null);
  const [contextFiles, setContextFiles] = useState<File[]>([]);
  const [contextText, setContextText] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");

  useEffect(() => {
    if (!variants.some((variant) => variant.id.toString() === variantId)) {
      setVariantId(variants[0]?.id.toString() ?? "");
    }
  }, [variantId, variants]);

  const refreshAssessments = useCallback(async () => {
    setAssessments(await api<AssessmentSummary[]>("/api/assessments"));
  }, []);

  useEffect(() => {
    let active = true;
    api<AssessmentSummary[]>("/api/assessments")
      .then((items) => {
        if (active) setAssessments(items);
      })
      .catch((reason: unknown) => {
        if (active) {
          setError(reason instanceof Error ? reason.message : "Unable to load assessments.");
        }
      });
    return () => {
      active = false;
    };
  }, []);

  const activeAnswerSet = useMemo(
    () => assessment?.answer_sets.find((answerSet) => answerSet.id === selectedSetId) ?? null,
    [assessment, selectedSetId],
  );
  const selectedItem = editableItems.find((item) => item.id === selectedItemId) ?? null;
  const questionPaperAsset = assessment?.assets.find((asset) => asset.role === "question_paper");

  useEffect(() => {
    if (!activeAnswerSet) {
      setEditableItems([]);
      setSelectedItemId(null);
      setHasChanges(false);
      return;
    }
    setEditableItems(activeAnswerSet.items);
    setSelectedItemId(activeAnswerSet.items[0]?.id ?? null);
    setHasChanges(false);
  }, [assessment?.id, selectedSetId]);

  function startNewAssessment() {
    setAssessment(null);
    setTitle("");
    setVariantId(variants[0]?.id.toString() ?? "");
    setQuestionPaper(null);
    setContextFiles([]);
    setContextText("");
    setError("");
    setNotice("");
    setView("create");
  }

  async function openAssessment(id: number) {
    setBusy("Loading assessment…");
    setError("");
    setNotice("");
    try {
      const detail = await api<AssessmentDetail>(`/api/assessments/${id}`);
      setAssessment(detail);
      setContextText(detail.context_text);
      setTitle(detail.title);
      setSelectedSetId(detail.answer_sets[0]?.id ?? null);
      setEditableItems(detail.answer_sets[0]?.items ?? []);
      setSelectedItemId(detail.answer_sets[0]?.items[0]?.id ?? null);
      setHasChanges(false);
      setView("detail");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load this assessment.");
    } finally {
      setBusy("");
    }
  }

  function selectAnswerSet(value: string) {
    const nextId = Number(value);
    if (hasChanges && !window.confirm("Discard your unsaved model-answer edits?")) return;
    setSelectedSetId(nextId);
  }

  function updateItem(itemId: number, update: (item: AnswerItem) => AnswerItem) {
    setEditableItems((items) =>
      items.map((item) => (item.id === itemId ? update(item) : item)),
    );
    setHasChanges(true);
  }

  async function createAssessment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!questionPaper || !variantId) {
      setError("Choose a question paper and a subject variant.");
      return;
    }
    setBusy("Uploading assessment…");
    setError("");
    setNotice("");
    try {
      const formData = new FormData();
      formData.set("title", title);
      formData.set("variant_id", variantId);
      formData.set("context_text", contextText);
      formData.set("question_paper", questionPaper);
      for (const file of contextFiles) formData.append("context_files", file);
      const detail = await api<AssessmentDetail>("/api/assessments", {
        method: "POST",
        body: formData,
      });
      setAssessment(detail);
      setSelectedSetId(null);
      setNotice("Assessment uploaded. Add context or generate a model-answer draft.");
      setView("detail");
      await refreshAssessments();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to upload the assessment.");
    } finally {
      setBusy("");
    }
  }

  async function saveAssessmentContext(): Promise<AssessmentDetail | null> {
    if (!assessment) return null;
    return api<AssessmentDetail>(`/api/assessments/${assessment.id}`, {
      method: "PUT",
      body: JSON.stringify({ title, context_text: contextText }),
    });
  }

  async function generateAnswers() {
    if (!assessment) return;
    if (hasChanges && !window.confirm("Discard unsaved answer edits and generate a new version?")) return;
    setBusy("Generating model answers…");
    setError("");
    setNotice("");
    try {
      const updated = await saveAssessmentContext();
      if (updated) setAssessment(updated);
      await api<AnswerSet>(`/api/assessments/${assessment.id}/generate`, {
        method: "POST",
      });
      const detail = await api<AssessmentDetail>(`/api/assessments/${assessment.id}`);
      setAssessment(detail);
      setSelectedSetId(detail.answer_sets[0]?.id ?? null);
      setNotice("A new model-answer draft is ready for human review.");
      await refreshAssessments();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to generate model answers.");
    } finally {
      setBusy("");
    }
  }

  async function saveAnswerEdits() {
    if (!assessment || !activeAnswerSet) return;
    setBusy("Saving edits…");
    setError("");
    setNotice("");
    try {
      const updated = await api<AnswerSet>(
        `/api/assessments/${assessment.id}/answer-sets/${activeAnswerSet.id}`,
        {
          method: "PUT",
          body: JSON.stringify({
            items: editableItems.map(({ id, answer_text, rubric, total_marks }) => ({
              id,
              answer_text,
              rubric,
              total_marks,
            })),
          }),
        },
      );
      setAssessment((current) =>
        current
          ? {
              ...current,
              answer_sets: current.answer_sets.map((answerSet) =>
                answerSet.id === updated.id ? updated : answerSet,
              ),
            }
          : current,
      );
      setNotice("Model-answer edits saved. The answer set is a draft again.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to save these edits.");
    } finally {
      setBusy("");
    }
  }

  async function transitionAnswerSet(
    action: "review" | "publish",
    successMessage: string,
  ) {
    if (!assessment || !activeAnswerSet) return;
    setBusy(action === "review" ? "Marking reviewed…" : "Publishing…");
    setError("");
    setNotice("");
    try {
      const updated = await api<AnswerSet>(
        `/api/assessments/${assessment.id}/answer-sets/${activeAnswerSet.id}/${action}`,
        { method: "POST" },
      );
      setAssessment((current) =>
        current
          ? {
              ...current,
              answer_sets: current.answer_sets.map((answerSet) =>
                answerSet.id === updated.id ? updated : answerSet,
              ),
            }
          : current,
      );
      setNotice(successMessage);
      await refreshAssessments();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to update answer-set status.");
    } finally {
      setBusy("");
    }
  }

  async function saveContext() {
    setBusy("Saving context…");
    setError("");
    setNotice("");
    try {
      const updated = await saveAssessmentContext();
      if (updated) {
        setAssessment(updated);
        setNotice("Assessment details and model-answer context saved.");
        await refreshAssessments();
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to save assessment context.");
    } finally {
      setBusy("");
    }
  }

  async function removeAnswerSet() {
    if (!assessment || !activeAnswerSet) return;
    const answerSet = activeAnswerSet;
    if (!window.confirm(`Delete model-answer version v${answerSet.version}? This cannot be undone.`)) return;
    setBusy("Deleting model-answer version…");
    setError("");
    setNotice("");
    try {
      await api<void>(
        `/api/assessments/${assessment.id}/answer-sets/${answerSet.id}`,
        { method: "DELETE" },
      );
      const updated = await api<AssessmentDetail>(`/api/assessments/${assessment.id}`);
      setAssessment(updated);
      setSelectedSetId(updated.answer_sets[0]?.id ?? null);
      setNotice(`Model-answer version v${answerSet.version} deleted.`);
      await refreshAssessments();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to delete this model-answer version.");
    } finally {
      setBusy("");
    }
  }

  async function removeAssessment() {
    if (!assessment) return;
    const assessmentId = assessment.id;
    if (!window.confirm(`Delete "${assessment.title}", its question paper, all model-answer versions, and uploaded files? This cannot be undone.`)) return;
    setBusy("Deleting assessment and uploaded files…");
    setError("");
    setNotice("");
    try {
      const result = await api<{ storage_cleanup_complete: boolean }>(
        `/api/assessments/${assessmentId}`,
        { method: "DELETE" },
      );
      setAssessment(null);
      setSelectedSetId(null);
      setView("list");
      await refreshAssessments();
      if (result.storage_cleanup_complete) {
        setNotice("Assessment, question paper, and model-answer versions deleted.");
      } else {
        setError("Assessment deleted, but some stored files could not be removed. Contact an administrator.");
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to delete this assessment.");
    } finally {
      setBusy("");
    }
  }

  const contextAssets = assessment?.assets.filter((asset) => asset.role === "context") ?? [];

  return (
    <div className="assessment-workspace">
      {error && <p className="workspace-alert error" role="alert">{error}</p>}
      {notice && <p className="workspace-alert success" role="status">{notice}</p>}
      {busy && <p className="field-note" role="status">{busy}</p>}

      {view === "list" && (
        <section className="panel assessment-list-panel">
          <div className="list-heading">
            <div>
              <h2>Assessment papers</h2>
              <p>Upload question papers and create reviewable model-answer sets.</p>
            </div>
            <button type="button" className="primary-button" onClick={startNewAssessment}>
              New assessment <span aria-hidden="true">+</span>
            </button>
          </div>
          {assessments.length === 0 ? (
            <div className="empty-state">
              <span className="empty-icon">▤</span>
              <strong>No assessments yet</strong>
              <span>Upload a question paper to create the first model-answer draft.</span>
            </div>
          ) : (
            <div className="assessment-list">
              {assessments.map((item) => (
                <button
                  type="button"
                  className="assessment-list-item"
                  key={item.id}
                  onClick={() => void openAssessment(item.id)}
                >
                  <span className="assessment-list-icon" aria-hidden="true">▤</span>
                  <span className="assessment-list-copy">
                    <strong>{item.title}</strong>
                    <small>{item.subject_name} · Variant {item.variant_code}</small>
                  </span>
                  {item.status && <span className={`status-pill ${item.status}`}>{item.status}</span>}
                  <span className="assessment-version">
                    {item.latest_version ? `v${item.latest_version}` : "No draft"}
                  </span>
                </button>
              ))}
            </div>
          )}
        </section>
      )}

      {view === "create" && (
        <section className="panel assessment-create-panel">
          <div className="list-heading">
            <div>
              <h2>New assessment</h2>
              <p>Files are stored privately. Gemini receives the question paper and context to generate a draft.</p>
            </div>
            <button type="button" className="quiet-button" onClick={() => setView("list")}>Back to papers</button>
          </div>
          <form className="workspace-form assessment-create-form" onSubmit={(event) => void createAssessment(event)}>
            <div className="form-grid">
              <div>
                <label htmlFor="assessment-title">Assessment name</label>
                <input id="assessment-title" value={title} onChange={(event) => setTitle(event.target.value)} maxLength={200} required />
              </div>
              <div>
                <label htmlFor="assessment-variant">Subject variant</label>
                <select id="assessment-variant" value={variantId} onChange={(event) => setVariantId(event.target.value)} required disabled={!variants.length}>
                  {variants.map((variant) => <option key={variant.id} value={variant.id}>{variant.label}</option>)}
                </select>
                {!variants.length && <span className="field-note">No subject variants are available to your account.</span>}
              </div>
            </div>
            <div className="form-grid">
              <div>
                <label htmlFor="question-paper-file">Question paper</label>
                <input
                  id="question-paper-file"
                  type="file"
                  accept={PAPER_ACCEPT}
                  required
                  onChange={(event) => setQuestionPaper(event.target.files?.[0] ?? null)}
                />
                <span className="field-note">PDF, PNG, JPEG, or DOCX · 25 MB · 100 PDF pages maximum</span>
              </div>
              <div>
                <label htmlFor="context-files">Supporting context files</label>
                <input
                  id="context-files"
                  type="file"
                  accept={CONTEXT_ACCEPT}
                  multiple
                  onChange={(event) => setContextFiles(Array.from(event.target.files ?? []))}
                />
                <span className="field-note">Up to 5 files: PDF, PNG, JPEG, DOCX, or TXT</span>
              </div>
            </div>
            <div>
              <label htmlFor="assessment-context">Additional answer context</label>
              <textarea
                id="assessment-context"
                rows={5}
                maxLength={100000}
                value={contextText}
                onChange={(event) => setContextText(event.target.value)}
                placeholder="Add syllabus references, expected depth, marking guidance, or other relevant context."
              />
            </div>
            <div className="assessment-selected-files">
              {questionPaper && <span>Question paper: {questionPaper.name}</span>}
              {contextFiles.map((file) => <span key={`${file.name}-${file.size}`}>Context: {file.name}</span>)}
            </div>
            <div className="form-actions">
              <span className="field-note">Generated answers and PDF highlights must be reviewed by a person.</span>
              <button type="submit" className="primary-button" disabled={Boolean(busy) || !variants.length}>
                Upload paper <span aria-hidden="true">→</span>
              </button>
            </div>
          </form>
        </section>
      )}

      {view === "detail" && assessment && (
        <>
          <div className="assessment-detail-toolbar">
            <button type="button" className="quiet-button" onClick={() => setView("list")}>← All papers</button>
            <span className="assessment-subject">{assessment.subject_name} · Variant {assessment.variant_code}</span>
            {canDelete && (
              <button
                type="button"
                className="danger-link"
                disabled={Boolean(busy)}
                onClick={() => void removeAssessment()}
              >
                Delete paper and answers
              </button>
            )}
          </div>
          <div className="assessment-split">
            <section className="panel assessment-paper-panel">
              <div className="assessment-panel-heading">
                <div><h2>{assessment.title}</h2><p>Question paper</p></div>
                <span className="count-badge">{questionPaperAsset?.original_filename}</span>
              </div>
              {selectedItem && selectedItem.source_regions.length === 0 && (
                <p className="coordinate-note">Gemini could not confidently locate this question on the paper.</p>
              )}
              {questionPaperAsset
                ? <PdfOverlayViewer asset={questionPaperAsset} highlightRegions={selectedItem?.source_regions ?? []} />
                : <div className="empty-state"><strong>Question paper unavailable</strong></div>}
            </section>

            <div className="assessment-right-column">
              <section className="panel assessment-context-panel">
                <div className="assessment-panel-heading">
                  <div><h2>Model-answer context</h2><p>Update context before generating another version.</p></div>
                </div>
                {contextAssets.length > 0 && (
                  <ul className="assessment-context-files">
                    {contextAssets.map((asset) => <li key={asset.id}>{asset.original_filename}</li>)}
                  </ul>
                )}
                <textarea
                  aria-label="Additional model-answer context"
                  rows={4}
                  maxLength={100000}
                  value={contextText}
                  onChange={(event) => setContextText(event.target.value)}
                />
                <div className="assessment-context-actions">
                  <button type="button" className="quiet-button" onClick={() => void saveContext()} disabled={Boolean(busy)}>
                    Save context
                  </button>
                  <button type="button" className="primary-button" onClick={() => void generateAnswers()} disabled={Boolean(busy)}>
                    {assessment.answer_sets.length ? "Generate new version" : "Generate model answers"}
                  </button>
                </div>
              </section>

              {assessment.answer_sets.length > 0 && (
                <section className="panel answer-set-panel">
                  <div className="assessment-panel-heading">
                    <div><h2>Model answers</h2><p>Click a question to highlight its location on the paper.</p></div>
                    <select
                      aria-label="Answer set version"
                      value={selectedSetId ?? ""}
                      onChange={(event) => selectAnswerSet(event.target.value)}
                    >
                      {assessment.answer_sets.map((answerSet) => (
                        <option key={answerSet.id} value={answerSet.id}>
                          v{answerSet.version} · {answerSet.status}
                        </option>
                      ))}
                    </select>
                  </div>
                  {activeAnswerSet && (
                    <>
                      <div className="answer-set-meta">
                        <span className={`status-pill ${activeAnswerSet.status}`}>{activeAnswerSet.status}</span>
                        <span>Generated with {activeAnswerSet.model_name}</span>
                      </div>
                      <div className="answer-question-list">
                        {editableItems.map((item) => (
                          <article className={`answer-question-card ${selectedItemId === item.id ? "selected" : ""}`} key={item.id}>
                            <button
                              type="button"
                              className="answer-question-select"
                              aria-pressed={selectedItemId === item.id}
                              onClick={() => setSelectedItemId(item.id)}
                            >
                              <span>{item.question_label}</span>
                              <span>{item.total_marks === null ? "Marks not specified" : `${item.total_marks} marks`}</span>
                            </button>
                            <p className="answer-question-text">{item.question_text}</p>
                            <label>
                              Model answer
                              <textarea
                                rows={5}
                                value={item.answer_text}
                                disabled={activeAnswerSet.status === "published" || activeAnswerSet.status === "superseded"}
                                onChange={(event) => updateItem(item.id, (current) => ({ ...current, answer_text: event.target.value }))}
                              />
                            </label>
                            <div className="rubric-editor">
                              <div className="rubric-editor-heading">
                                <span>Marking rubric</span>
                                {activeAnswerSet.status !== "published" && activeAnswerSet.status !== "superseded" && (
                                  <button
                                    type="button"
                                    className="text-button"
                                    onClick={() => updateItem(item.id, (current) => ({
                                      ...current,
                                      rubric: [...current.rubric, { criterion: "", marks: null }],
                                    }))}
                                  >
                                    Add criterion
                                  </button>
                                )}
                              </div>
                              {item.rubric.map((criterion, index) => (
                                <RubricEditor
                                  key={`${item.id}-${index}`}
                                  criterion={criterion}
                                  index={index}
                                  disabled={activeAnswerSet.status === "published" || activeAnswerSet.status === "superseded"}
                                  onChange={(next) => updateItem(item.id, (current) => ({
                                    ...current,
                                    rubric: current.rubric.map((entry, entryIndex) => entryIndex === index ? next : entry),
                                  }))}
                                  onRemove={() => updateItem(item.id, (current) => ({
                                    ...current,
                                    rubric: current.rubric.filter((_, entryIndex) => entryIndex !== index),
                                  }))}
                                />
                              ))}
                            </div>
                            <label className="total-marks-editor">
                              Total marks
                              <input
                                type="number"
                                min="0"
                                value={item.total_marks ?? ""}
                                disabled={activeAnswerSet.status === "published" || activeAnswerSet.status === "superseded"}
                                onChange={(event) => updateItem(item.id, (current) => ({
                                  ...current,
                                  total_marks: event.target.value === "" ? null : Number(event.target.value),
                                }))}
                              />
                            </label>
                          </article>
                        ))}
                      </div>
                      <div className="answer-set-actions">
                        {activeAnswerSet.status !== "published" && activeAnswerSet.status !== "superseded" && (
                          <button type="button" className="quiet-button" disabled={Boolean(busy) || !hasChanges} onClick={() => void saveAnswerEdits()}>
                            Save edits
                          </button>
                        )}
                        {activeAnswerSet.status === "draft" && (
                          <button type="button" className="primary-button" disabled={Boolean(busy) || hasChanges} onClick={() => void transitionAnswerSet("review", "Answer set marked reviewed.")}>
                            Mark reviewed
                          </button>
                        )}
                        {activeAnswerSet.status === "reviewed" && canPublish && (
                          <button type="button" className="primary-button" disabled={Boolean(busy)} onClick={() => void transitionAnswerSet("publish", "Reviewed answer set published.")}>
                            Publish answer set
                          </button>
                        )}
                        {canDelete && (
                          <button
                            type="button"
                            className="danger-link"
                            disabled={Boolean(busy)}
                            onClick={() => void removeAnswerSet()}
                          >
                            Delete this version
                          </button>
                        )}
                      </div>
                    </>
                  )}
                </section>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function RubricEditor({
  criterion,
  index,
  disabled,
  onChange,
  onRemove,
}: {
  criterion: RubricCriterion;
  index: number;
  disabled: boolean;
  onChange: (criterion: RubricCriterion) => void;
  onRemove: () => void;
}) {
  return (
    <div className="rubric-row">
      <label>
        Criterion {index + 1}
        <input
          value={criterion.criterion}
          disabled={disabled}
          onChange={(event) => onChange({ ...criterion, criterion: event.target.value })}
        />
      </label>
      <label>
        Marks
        <input
          type="number"
          min="0"
          value={criterion.marks ?? ""}
          disabled={disabled}
          onChange={(event) => onChange({
            ...criterion,
            marks: event.target.value === "" ? null : Number(event.target.value),
          })}
        />
      </label>
      {!disabled && <button type="button" className="danger-link" aria-label={`Remove criterion ${index + 1}`} onClick={onRemove}>Remove</button>}
    </div>
  );
}
