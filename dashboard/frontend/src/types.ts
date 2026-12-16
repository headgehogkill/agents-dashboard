export type RunStatus = "queued" | "running" | "completed" | "failed" | "cancelled";
export type DigestKind = "morning" | "evening";

export interface AgentAction {
  id: string;
  title: string;
  description: string;
  params: Record<string, unknown>;
}

export interface Agent {
  id: string;
  name: string;
  description: string;
  version: string;
  available: boolean;
  actions: AgentAction[];
}

export interface Artifact {
  id: string;
  run_id: string;
  kind: string;
  name: string;
  mime_type: string;
  size_bytes: number;
  created_at: string;
  content_url: string;
  download_url: string;
}

export interface TableColumn {
  key: string;
  title: string;
}

export type ResultBlock =
  | { type: "markdown"; title?: string; content?: string; artifact_id?: string }
  | {
      type: "table";
      title?: string;
      columns: TableColumn[];
      rows: Array<Record<string, unknown>>;
    }
  | { type: "image"; title?: string; artifact_id: string; alt?: string }
  | { type: "file"; title?: string; artifact_id: string }
  | { type: "custom"; title?: string; component: string; data: unknown };

export interface Metric {
  name: string;
  label?: string;
  value: number;
  unit?: string;
  dimensions?: Record<string, string>;
}

export interface RunResult {
  schema_version: string;
  blocks: ResultBlock[];
  metrics: Metric[];
}

export interface Run {
  id: string;
  agent_id: string;
  action: string;
  status: RunStatus;
  params: { kind?: DigestKind };
  result: RunResult;
  summary: string;
  error: string | null;
  log_output: string;
  exit_code: number | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  artifacts: Artifact[];
}

export interface CalendarEvent {
  uid: string;
  calendar: string;
  summary: string;
  date: string;
  start: string | null;
  end: string | null;
  end_date: string;
  all_day: boolean;
  location: string;
  description: string;
  repeated: boolean;
  attendees_count: number;
}

export interface CalendarSource {
  calendar: number;
  name: string;
  type: string;
  status: "ok" | "error";
  events_count: number;
  error: string | null;
}

export interface CalendarActivities {
  status: "ok" | "partial" | "error" | "not_configured";
  calendars: CalendarSource[];
  events: CalendarEvent[];
}

export interface TodoTask {
  id: string;
  content: string;
  description: string;
  project: string;
  priority: "p1" | "p2" | "p3" | "p4" | string;
  labels: string[];
  due: string;
  due_time: string | null;
  url: string;
}

export interface TodoistActivities {
  status: "ok" | "error" | "not_configured";
  tasks_count: number;
  tasks: TodoTask[];
  error: string | null;
}

export interface ActivitiesData {
  date: string;
  timezone: string;
  generated_at: string;
  calendar: CalendarActivities;
  todoist: TodoistActivities;
  jira: JiraSummary;
}

export interface JiraSummary {
  status: "ok" | "error" | "not_configured";
  project_name: string;
  project_key: string;
  total: number;
  done: number;
  open: number;
  url: string;
  error: string | null;
}
