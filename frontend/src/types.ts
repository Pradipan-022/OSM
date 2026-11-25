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
  subject_name: string;
  variant_code: string;
};
