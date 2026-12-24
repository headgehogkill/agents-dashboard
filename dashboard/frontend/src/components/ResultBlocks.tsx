import { useEffect, useState } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { AlertCircle, Download } from "lucide-react";
import { api } from "../api";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { Metric, ResultBlock } from "../types";

const markdownComponents: Components = {
  img: ({ src, alt, title }) => {
    if (typeof src === "string" && src.startsWith("/api/artifacts/")) {
      return <img src={src} alt={alt || ""} title={title} loading="lazy" />;
    }
    return <span className="blocked-image">Внешнее изображение заблокировано{alt ? `: ${alt}` : ""}</span>;
  },
};

function Markdown({ content }: { content: string }) {
  return (
    <div className="markdown-body">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={markdownComponents}>{content}</ReactMarkdown>
    </div>
  );
}

function MarkdownArtifact({ url }: { url: string }) {
  const [content, setContent] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setContent("");
    setError("");
    api
      .artifactText(url)
      .then((value) => {
        if (active) setContent(value);
      })
      .catch((reason: Error) => {
        if (active) setError(reason.message);
      });
    return () => {
      active = false;
    };
  }, [url]);

  if (error) {
    return (
      <Alert variant="error">
        <AlertCircle aria-hidden="true" />
        <AlertTitle>Не удалось загрузить отчёт</AlertTitle>
        <AlertDescription>{error}</AlertDescription>
      </Alert>
    );
  }
  if (!content) {
    return (
      <div className="loading-block space-y-3">
        <Skeleton className="mx-auto h-4 w-2/3" />
        <span>Загрузка отчёта…</span>
      </div>
    );
  }
  return <Markdown content={content} />;
}

function BlockView({ block }: { block: ResultBlock }) {
  if (block.type === "markdown") {
    return (
      <section className="result-section">
        {block.title && <h3 className="section-title">{block.title}</h3>}
        {block.content ? (
          <Markdown content={block.content} />
        ) : block.artifact_id ? (
          <MarkdownArtifact url={`/api/artifacts/${block.artifact_id}/content`} />
        ) : (
          <p className="muted">Текстовый блок пуст.</p>
        )}
      </section>
    );
  }

  if (block.type === "table") {
    return (
      <section className="result-section">
        {block.title && <h3 className="section-title">{block.title}</h3>}
        <div className="table-scroll">
          <Table className="data-table">
            <TableHeader>
              <TableRow>{block.columns.map((column) => <TableHead key={column.key}>{column.title}</TableHead>)}</TableRow>
            </TableHeader>
            <TableBody>
              {block.rows.map((row, rowIndex) => (
                <TableRow key={rowIndex}>
                  {block.columns.map((column) => {
                    const value = row[column.key];
                    return (
                      <TableCell key={column.key}>
                        {value === null || value === undefined
                          ? "—"
                          : typeof value === "object"
                            ? JSON.stringify(value)
                            : String(value)}
                      </TableCell>
                    );
                  })}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </section>
    );
  }

  if (block.type === "image") {
    return (
      <section className="result-section">
        {block.title && <h3 className="section-title">{block.title}</h3>}
        <img
          className="result-image"
          src={`/api/artifacts/${block.artifact_id}/content`}
          alt={block.alt || block.title || "Результат агента"}
        />
      </section>
    );
  }

  if (block.type === "file") {
    return (
      <Button
        variant="secondary"
        className="file-block h-auto"
        render={<a href={`/api/artifacts/${block.artifact_id}/download`} />}
      >
        <Download aria-hidden="true" />
        {block.title || "Скачать файл"}
      </Button>
    );
  }

  return (
    <section className="result-section">
      <h3 className="section-title">{block.title || block.component}</h3>
      <p className="muted">Специализированное представление будет добавлено отдельно.</p>
      <pre className="json-block">{JSON.stringify(block.data, null, 2)}</pre>
    </section>
  );
}

export function MetricCards({ metrics }: { metrics: Metric[] }) {
  if (!metrics.length) return null;
  return (
    <div className="metric-grid">
      {metrics.map((metric, index) => (
        <Card className="metric-card !gap-0 !py-0" key={`${metric.name}-${index}`}>
          <span>{metric.label || metric.name}</span>
          <strong>{metric.value}{metric.unit ? ` ${metric.unit}` : ""}</strong>
        </Card>
      ))}
    </div>
  );
}

export default function ResultBlocks({ blocks }: { blocks: ResultBlock[] }) {
  if (!blocks.length) {
    return <div className="empty-result">Результат появится после завершения запуска.</div>;
  }
  return <>{blocks.map((block, index) => <BlockView key={`${block.type}-${index}`} block={block} />)}</>;
}
