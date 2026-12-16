import type { Run } from "../types";
import { formatBytes, formatDate, formatDuration, statusLabels } from "../format";
import ResultBlocks, { MetricCards } from "./ResultBlocks";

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
        <span className={`status status-${run.status}`}>
          {run.status === "running" && <span className="spinner" />}
          {statusLabels[run.status]}
        </span>
      </div>

      <dl className="run-meta">
        <div><dt>Создан</dt><dd>{formatDate(run.created_at)}</dd></div>
        <div><dt>Длительность</dt><dd>{formatDuration(run)}</dd></div>
        <div><dt>Тип</dt><dd>{run.params.kind === "evening" ? "Вечерняя" : "Утренняя"}</dd></div>
      </dl>

      {run.error && <div className="error-banner"><strong>Ошибка</strong><p>{run.error}</p></div>}

      <MetricCards metrics={run.result.metrics} />
      <ResultBlocks blocks={run.result.blocks} />

      {run.artifacts.length > 0 && (
        <section className="artifacts-section">
          <h3 className="section-title">Файлы</h3>
          <div className="artifact-list">
            {run.artifacts.map((artifact) => (
              <a href={artifact.download_url} className="artifact" key={artifact.id}>
                <span className="artifact-icon" aria-hidden="true">↓</span>
                <span><strong>{artifact.name}</strong><small>{formatBytes(artifact.size_bytes)}</small></span>
              </a>
            ))}
          </div>
        </section>
      )}

      {run.log_output && (
        <details className="log-details">
          <summary>Журнал выполнения</summary>
          <pre>{run.log_output}</pre>
        </details>
      )}
    </div>
  );
}
