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
