import { AlertCircle, ChevronDown, Download } from "lucide-react";
import type { Run } from "../types";
import { formatBytes, formatDate, formatDuration, statusLabels } from "../format";
import ResultBlocks, { MetricCards } from "./ResultBlocks";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsiblePanel, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Spinner } from "@/components/ui/spinner";

export default function RunDetail({ run }: { run: Run | null }) {
  if (!run) {
    return (
      <div className="detail-empty">
        <div className="empty-icon" aria-hidden="true">⌁</div>
        <h2>Выберите запуск</h2>
        <p>Здесь появятся результат, созданные файлы и журнал выполнения.</p>
      </div>
    );
  }

  return (
    <div className="run-detail">
      <div className="detail-heading">
        <div>
          <div className="eyebrow">Результат запуска</div>
          <h2>{run.summary}</h2>
          <div className="run-id">ID {run.id}</div>
        </div>
        <Badge variant={run.status === "failed" ? "destructive" : "secondary"} className={`status status-${run.status}`}>
          {run.status === "running" && <Spinner className="size-3" />}
          {statusLabels[run.status]}
        </Badge>
      </div>

      <dl className="run-meta">
        <div><dt>Создан</dt><dd>{formatDate(run.created_at)}</dd></div>
        <div><dt>Длительность</dt><dd>{formatDuration(run)}</dd></div>
        <div><dt>Тип</dt><dd>{run.params.kind === "evening" ? "Вечерняя" : "Утренняя"}</dd></div>
      </dl>

      {run.error && (
        <Alert variant="error">
          <AlertCircle aria-hidden="true" />
          <AlertTitle>Ошибка</AlertTitle>
          <AlertDescription>{run.error}</AlertDescription>
        </Alert>
      )}

      <MetricCards metrics={run.result.metrics} />
      <ResultBlocks blocks={run.result.blocks} />

      {run.artifacts.length > 0 && (
        <section className="artifacts-section">
          <h3 className="section-title">Файлы</h3>
          <div className="artifact-list">
            {run.artifacts.map((artifact) => (
              <Button
                variant="outline"
                className="artifact h-auto justify-start"
                key={artifact.id}
                render={<a href={artifact.download_url} />}
              >
                <span className="artifact-icon" aria-hidden="true"><Download /></span>
                <span><strong>{artifact.name}</strong><small>{formatBytes(artifact.size_bytes)}</small></span>
              </Button>
            ))}
          </div>
        </section>
      )}

      {run.log_output && (
        <Collapsible className="log-details">
          <CollapsibleTrigger
            render={(
              <Button variant="ghost" size="sm" className="group h-auto px-0 text-muted-foreground" />
            )}
          >
            Журнал выполнения
            <ChevronDown className="transition-transform group-data-[state=open]:rotate-180" aria-hidden="true" />
          </CollapsibleTrigger>
          <CollapsiblePanel>
            <pre>{run.log_output}</pre>
          </CollapsiblePanel>
        </Collapsible>
      )}
    </div>
  );
}
