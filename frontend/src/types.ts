export type User = {
  email: string;
  role: "admin" | "evaluator";
  password_set: boolean;
  is_active: boolean;
};

export type EvaluatorInvite = User & {
  setup_code: string | null;
};

export type OrganizationProfile = {
  id: number;
  name: string;
};

export type SubjectVariant = {
  id: number;
  code: string;
};

export type Subject = {
  id: number;
  name: string;
  variants: SubjectVariant[];
};

export type Assignment = {
  id: number;
  evaluator_email: string;
  evaluator_active: boolean;
  subject_id: number;
  subject_name: string;
  variant_id: number;
  variant_code: string;
};

export type MyAssignment = {
  id: number;
  variant_id: number;
  subject_name: string;
  variant_code: string;
};

export type SourceRegion = {
  page_number: number;
  x: number;
  y: number;
  width: number;
  height: number;
};

export type RubricCriterion = {
  criterion: string;
  marks: number | null;
};

export type AnswerItem = {
  id: number;
  position: number;
  question_label: string;
  question_text: string;
  answer_text: string;
  rubric: RubricCriterion[];
  total_marks: number | null;
  source_regions: SourceRegion[];
};

export type AnswerSet = {
  id: number;
  version: number;
  status: "draft" | "reviewed" | "published" | "superseded";
  context_text: string;
  model_name: string;
  generated_by: string;
  reviewed_by: string | null;
  published_by: string | null;
  created_at: string;
  reviewed_at: string | null;
  published_at: string | null;
  items: AnswerItem[];
};

export type AssessmentAsset = {
  id: number;
  role: "question_paper" | "context";
  original_filename: string;
  content_type: string;
  size_bytes: number;
  preview_content_type: string | null;
  preview_url: string | null;
};

export type AssessmentSummary = {
  id: number;
  title: string;
  variant_id: number;
  subject_name: string;
  variant_code: string;
  created_by: string;
  created_at: string;
  latest_version: number | null;
  status: AnswerSet["status"] | null;
};

export type AssessmentDetail = {
  id: number;
  title: string;
  variant_id: number;
  subject_name: string;
  variant_code: string;
  context_text: string;
  created_by: string;
  created_at: string;
  assets: AssessmentAsset[];
  answer_sets: AnswerSet[];
};

export type AnswerEvaluationSummary = {
  id: number;
  original_filename: string;
  page_count: number;
  approved_by: string;
  created_at: string;
};

export type AnswerEvaluation = AnswerEvaluationSummary & {
  extracted_text: string;
  content_url: string;
};

export type ExtractedPageText = {
  page_number: number;
  text: string;
};
