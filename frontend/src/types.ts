export type EvidenceType = "observed" | "inferred" | "estimated" | "user_corrected" | "unavailable";
export type Confidence = "high" | "medium" | "low" | "insufficient" | "none";

export interface Project {
  id: number;
  name: string;
  root_path: string;
  repository_remote: string;
  default_branch: string;
  created_at: string;
  last_activity_at: string | null;
  settings: Record<string, unknown>;
}

export interface Period {
  key: string;
  label: string;
  start: string;
  end: string;
  comparison_start: string;
  comparison_end: string;
}

export interface Metric {
  key: string;
  label: string;
  value: string | null;
  available: boolean;
  definition: string;
  evidence_type: EvidenceType;
  confidence: Confidence;
  empty_message: string;
}

export interface ValidationCheck {
  id: number;
  name: string;
  type: string;
  status: string;
  command: string;
  created_at: string;
  duration_ms: number;
  stale: boolean;
  evidence_type: EvidenceType;
}

export interface WorkUnit {
  id: number;
  project_id: number;
  project: string;
  root_path: string;
  title: string;
  status: string;
  started_at: string;
  ended_at: string;
  duration_seconds: number | null;
  branch: string;
  commit: string;
  pull_request: string | null;
  outcome: string;
  completed: boolean;
  delivery_state: string;
  delivery_evidence: EvidenceType;
  category: string;
  grouping_confidence: number;
  confidence: Confidence;
  attribution_state: "direct" | "likely" | "user_corrected" | "unattributed";
  attribution_explanation: string;
  source: string;
  usage: {
    tokens: number;
    sessions: number;
    exact_tokens: number;
    estimated_tokens: number;
    unknown_tokens: number;
    exact_percent: number;
    provider_models: Array<{ provider: string; model: string; tokens: number }>;
    evidence_type: EvidenceType;
  };
  output: {
    files_referenced: string[];
    files_modified: string[];
    structural_changes: number;
    tests_referenced: string[];
    documentation_referenced: string[];
    configuration_referenced: string[];
    evidence_type: EvidenceType;
  };
  validation: {
    state: string;
    recorded: boolean;
    current_passed: boolean;
    first_pass: boolean | null;
    checks: ValidationCheck[];
    evidence_type: EvidenceType;
  };
  rework: {
    cycles: number | null;
    repeat_scope_count: number;
    confidence: Confidence;
  };
}

export interface Insight {
  id: string | number;
  type: string;
  title: string;
  observation: string;
  evidence: string;
  why_it_matters: string;
  recommendation: string;
  confidence: Confidence;
  affected_work_units: Array<{ id: number; title: string }>;
  created_at: string;
  state: string;
  evidence_type: EvidenceType;
  destination: string;
}

export interface ProviderHealth {
  provider: string;
  status: string;
  last_event: string | null;
  parser_version: string;
  processed: number;
  skipped: number;
  unknown: number;
  last_error: string;
  explanation: string;
  action: string;
}

export interface ProductData {
  meta: {
    generated_at: string;
    scope: { type: string; id: number | string | null; label: string };
    period: Period;
    projects: Project[];
    last_refresh: string | null;
  };
  overview: {
    readiness: string;
    narrative: string;
    metrics: Metric[];
    counts: Record<string, number>;
    setup_checklist: Array<{ key: string; label: string; complete: boolean }>;
  };
  work_units: WorkUnit[];
  insights: Insight[];
  usage: {
    totals: Record<string, number | string | null>;
    by_provider: Array<{ provider: string; tokens: number }>;
    by_model: Array<{ provider: string; model: string; tokens: number }>;
    by_project: Array<{ project_id: number; project: string; tokens: number }>;
    by_date: Array<{ date: string; tokens: number }>;
    folder_note: string;
  };
  models: {
    rows: Array<{
      category: string;
      provider: string;
      model: string;
      sample_size: number;
      confidence: Confidence;
      median_tokens_completed: number | null;
      median_tokens_validated: number | null;
      first_pass_rate: number | null;
      completion_rate: number | null;
      median_duration_seconds: number | null;
      rework_cycles: number | null;
      warning: string;
    }>;
    comparable_categories: number;
    summary: string;
  };
  data_health: {
    overall: { level: string; label: string; explanation: string };
    usage: Record<string, number>;
    attribution: Record<string, number>;
    validation: Record<string, number>;
    providers: ProviderHealth[];
    missing_evidence: Array<{ title: string; action: string }>;
  };
  settings: {
    scope: string;
    privacy_mode: string;
    retention_days: number | null;
    prompt_storage: string;
    source_storage: string;
    network: string;
    validation_commands?: string[];
    exclusions?: string[];
  };
}

export interface TimelineEvent {
  timestamp: string;
  type: string;
  title: string;
  detail: string;
  evidence_type: EvidenceType;
}

export interface WorkUnitDetail extends WorkUnit {
  activity: Record<string, unknown>;
  sessions: Array<{
    id: number;
    provider: string;
    model: string;
    timestamp: string;
    tokens: number;
    usage_source: string;
    prompt: string;
    files: string[];
    evidence_type: EvidenceType;
  }>;
  changes: Array<Record<string, unknown>>;
  timeline: TimelineEvent[];
  corrections: Array<Record<string, unknown>>;
}
