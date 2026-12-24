import { useCallback, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { AlertCircle, ChevronDown, ExternalLink, RefreshCw } from "lucide-react";
import { api } from "../api";
import { formatDate } from "../format";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardHeader } from "@/components/ui/card";
import { Collapsible, CollapsiblePanel as CossCollapsiblePanel, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Skeleton } from "@/components/ui/skeleton";
import type { ActivitiesData, CalendarEvent, JiraSummary, TodoTask } from "../types";

type PanelId = "calendar" | "todoist" | "jira";
const PANELS_STORAGE_KEY = "activities.panels.v1";

function readPanels(): Record<PanelId, boolean> {
  const fallback: Record<PanelId, boolean> = { calendar: true, todoist: true, jira: true };
  try {
    const raw = localStorage.getItem(PANELS_STORAGE_KEY);
    if (!raw) return fallback;
    const saved = JSON.parse(raw) as Partial<Record<PanelId, boolean>>;
    return {
      calendar: saved.calendar !== false,
      todoist: saved.todoist !== false,
      jira: saved.jira !== false,
    };
  } catch {
    return fallback;
  }
}

function longDate(value: string): string {
  const formatted = new Intl.DateTimeFormat("ru-RU", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(new Date(`${value}T12:00:00`));
  return formatted.charAt(0).toUpperCase() + formatted.slice(1);
}

interface CollapsiblePanelProps {
  id: string;
  eyebrow: string;
  title: string;
  count?: number;
  extra?: ReactNode;
  open: boolean;
  onToggle: () => void;
  className?: string;
  children: ReactNode;
}

function CollapsiblePanel({
  id,
  eyebrow,
  title,
  count,
  extra,
  open,
  onToggle,
  className,
  children,
}: CollapsiblePanelProps) {
  const bodyId = `${id}-body`;
  return (
    <Collapsible open={open} onOpenChange={(nextOpen) => { if (nextOpen !== open) onToggle(); }}>
      <Card
        className={`activity-panel !gap-0 !py-0${open ? "" : " collapsed"}${className ? ` ${className}` : ""}`}
        aria-labelledby={`${id}-title`}
      >
        <CardHeader className="activity-panel-heading" onClick={onToggle}>
          <div>
            <div className="eyebrow">{eyebrow}</div>
            <h2 id={`${id}-title`}>{title}</h2>
          </div>
          <CardAction className="panel-heading-actions">
            {extra}
            {count !== undefined && <Badge variant="secondary" className="panel-count">{count}</Badge>}
            <CollapsibleTrigger
              render={(
                <Button
                  variant="outline"
                  size="icon-sm"
                  className="panel-toggle"
                  aria-label={`${open ? "Свернуть" : "Развернуть"} «${title}»`}
                  onClick={(event) => event.stopPropagation()}
                />
              )}
            >
              <ChevronDown aria-hidden="true" />
            </CollapsibleTrigger>
          </CardAction>
        </CardHeader>
        <CossCollapsiblePanel id={bodyId} keepMounted hidden={!open}>
          {children}
        </CossCollapsiblePanel>
      </Card>
    </Collapsible>
  );
}

function EventCard({ event }: { event: CalendarEvent }) {
  return (
    <article className="event-card">
      <div className="event-time">
        {event.all_day ? "Весь день" : `${event.start}–${event.end}`}
      </div>
      <div className="event-content">
        <h3>{event.summary}</h3>
        <div className="event-source">
          {event.calendar}{event.repeated ? " · повторяющееся" : ""}
        </div>
        {event.location && <div className="event-location">⌖ {event.location}</div>}
        {event.description && <p className="event-description">{event.description}</p>}
      </div>
    </article>
  );
}

function TaskCard({ task }: { task: TodoTask }) {
  return (
    <article className="task-card">
      <div className="task-heading">
        <Badge variant="secondary" className={`priority priority-${task.priority}`}>{task.priority}</Badge>
        <h3>{task.content}</h3>
      </div>
      <div className="task-meta">
        <span>{task.project}</span>
        <span>{task.due_time ? `Сегодня, ${task.due_time}` : "Сегодня, без времени"}</span>
      </div>
      {task.description && <p className="task-description">{task.description}</p>}
      <div className="task-footer">
        <div className="task-labels">
          {task.labels.map((label) => <Badge variant="outline" key={label}>#{label}</Badge>)}
        </div>
        <Button
          variant="link"
          size="sm"
          className="h-auto px-0 text-[10px]"
          render={<a href={task.url} target="_blank" rel="noreferrer" />}
        >Открыть в Todoist <ExternalLink aria-hidden="true" /></Button>
      </div>
    </article>
  );
}

function JiraDonut({ total, done, open }: { total: number; done: number; open: number }) {
  const share = total > 0 ? Math.round((done / total) * 100) : 0;
  const radius = 54;
  const circumference = 2 * Math.PI * radius;
  const doneLength = total > 0 ? (done / total) * circumference : 0;
  const description = `Выполнено ${done} из ${total} задач (${share}%), не закрыто ${open}`;

  return (
    <figure className="jira-chart">
      <div className="jira-donut">
        <svg viewBox="0 0 140 140" role="img" aria-label={description}>
          <circle className="jira-donut-track" cx="70" cy="70" r={radius} fill="none" strokeWidth="14" />
          <circle
            className="jira-donut-done"
            cx="70"
            cy="70"
            r={radius}
            fill="none"
            strokeWidth="14"
            strokeLinecap={doneLength > 0 ? "round" : "butt"}
            strokeDasharray={`${doneLength} ${circumference - doneLength}`}
            transform="rotate(-90 70 70)"
          />
        </svg>
        <div className="jira-donut-center" aria-hidden="true">
          <strong>{share}%</strong>
          <span>готово</span>
        </div>
      </div>
      <figcaption className="jira-chart-legend">
        <div className="jira-legend-done"><span className="jira-legend-dot" /><span>Выполнено</span><strong>{done}</strong></div>
        <div className="jira-legend-open"><span className="jira-legend-dot" /><span>Не закрыто</span><strong>{open}</strong></div>
        <div className="jira-legend-total"><span>Всего задач</span><strong>{total}</strong></div>
      </figcaption>
    </figure>
  );
}

function JiraContent({ jira }: { jira: JiraSummary }) {
  return (
    <>
      {jira.status === "error" && (
        <Alert variant="error" className="m-4 w-auto">
          <AlertCircle aria-hidden="true" />
          <AlertTitle>Ошибка Jira</AlertTitle>
          <AlertDescription>{jira.error}</AlertDescription>
        </Alert>
      )}
      {jira.status === "not_configured" && (
        <div className="activity-empty">
          <strong>Jira не настроена</strong>
          <p>Добавьте `JIRA_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN` и `JIRA_PROJECT_KEY` в `conf.env`.</p>
        </div>
      )}
      {jira.status === "ok" && (
        <div className="jira-body">
          <div className="jira-project">
            <span className="stat-label">Проект</span>
            <strong>{jira.project_name}</strong>
            <small>{jira.project_key}</small>
          </div>
          <JiraDonut total={jira.total} done={jira.done} open={jira.open} />
        </div>
      )}
    </>
  );
}

export default function ActivitiesPage() {
  const [data, setData] = useState<ActivitiesData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [panels, setPanels] = useState<Record<PanelId, boolean>>(readPanels);

  const togglePanel = (id: PanelId) => {
    setPanels((previous) => {
      const next = { ...previous, [id]: !previous[id] };
      try {
        localStorage.setItem(PANELS_STORAGE_KEY, JSON.stringify(next));
      } catch {
        // приватный режим или переполненное хранилище — состояние остаётся в памяти
      }
      return next;
    });
  };

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setData(await api.activities());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Не удалось загрузить активности");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const sourceErrors = data
    ? data.calendar.calendars.filter((source) => source.status === "error").length +
      (data.todoist.status === "error" ? 1 : 0) +
      (data.jira.status === "error" ? 1 : 0)
    : 0;

  return (
    <main className="page-shell activities-page">
      <section className="intro activities-intro">
        <div>
          <div className="eyebrow">Активности</div>
          <h1>Сегодня</h1>
          <p>{data ? longDate(data.date) : "Загружаем расписание и задачи на текущий день…"}</p>
        </div>
        <Button variant="outline" className="refresh-button h-auto" onClick={load} loading={loading}>
          {!loading && <RefreshCw className="size-3.5" aria-hidden="true" />}
          {loading ? "Обновляем…" : "Обновить"}
        </Button>
      </section>

      {error && (
        <Alert variant="error" className="action-error">
          <AlertCircle aria-hidden="true" />
          <AlertTitle>Не удалось загрузить активности</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}
      {loading && !data && (
        <Card className="activities-loading !gap-4 !py-0">
          <Skeleton className="h-4 w-1/2" />
          <Skeleton className="h-4 w-2/3" />
          <span>Получаем события календарей и задачи Todoist…</span>
        </Card>
      )}

      {data && (
        <section className="today-block" aria-label="Сегодня">
          <Card className="stats-grid activities-stats !gap-0 !py-0" aria-label="Сводка дня">
            <div><span className="stat-label">События</span><strong>{data.calendar.events.length}</strong><small>в календарях на сегодня</small></div>
            <div><span className="stat-label">Задачи</span><strong>{data.todoist.tasks_count}</strong><small>на сегодня в Todoist</small></div>
            <div><span className="stat-label">Календари</span><strong>{data.calendar.calendars.length}</strong><small>{data.calendar.status === "partial" ? "часть недоступна" : "проверено"}</small></div>
            <div><span className="stat-label">Ошибки источников</span><strong className={sourceErrors ? "danger-text" : ""}>{sourceErrors}</strong><small>{sourceErrors ? "данные могут быть неполными" : "все источники доступны"}</small></div>
          </Card>

          <div className="activities-meta">
            <span>Часовой пояс: {data.timezone}</span>
            <span>Обновлено: {formatDate(data.generated_at)}</span>
          </div>

          <div className="activities-grid">
            <CollapsiblePanel
              id="calendar"
              eyebrow="Расписание"
              title="Яндекс.Календарь"
              count={data.calendar.events.length}
              open={panels.calendar}
              onToggle={() => togglePanel("calendar")}
            >
              {data.calendar.calendars.length > 0 && (
                <div className="source-list">
                  {data.calendar.calendars.map((source) => (
                    <div className={`source-row ${source.status === "error" ? "source-error" : ""}`} key={source.calendar}>
                      <span className="source-dot" />
                      <span>{source.name}</span>
                      <small>{source.status === "ok" ? `${source.events_count} соб.` : source.error}</small>
                    </div>
                  ))}
                </div>
              )}

              <div className="activity-cards">
                {data.calendar.events.map((event) => (
                  <EventCard key={`${event.calendar}-${event.uid}-${event.date}-${event.start}`} event={event} />
                ))}
                {data.calendar.events.length === 0 && (
                  <div className="activity-empty">
                    <strong>Событий на сегодня нет</strong>
                    <p>{data.calendar.status === "not_configured" ? "Яндекс.Календарь не настроен." : "В доступных календарях события не найдены."}</p>
                  </div>
                )}
              </div>
            </CollapsiblePanel>

            <CollapsiblePanel
              id="todoist"
              eyebrow="План на день"
              title="Задачи Todoist"
              count={data.todoist.tasks_count}
              open={panels.todoist}
              onToggle={() => togglePanel("todoist")}
            >
              {data.todoist.status === "error" && (
                <Alert variant="error" className="m-4 w-auto">
                  <AlertCircle aria-hidden="true" />
                  <AlertTitle>Ошибка Todoist</AlertTitle>
                  <AlertDescription>{data.todoist.error}</AlertDescription>
                </Alert>
              )}
              <div className="activity-cards">
                {data.todoist.tasks.map((task) => <TaskCard key={task.id} task={task} />)}
                {data.todoist.tasks.length === 0 && (
                  <div className="activity-empty">
                    <strong>Задач на сегодня нет</strong>
                    <p>{data.todoist.status === "not_configured" ? "Todoist не настроен." : "Активные задачи со сроком на сегодня не найдены."}</p>
                  </div>
                )}
              </div>
            </CollapsiblePanel>
          </div>

          <CollapsiblePanel
            id="jira"
            eyebrow="Трекер"
            title="Jira"
            className="jira-panel"
            open={panels.jira}
            onToggle={() => togglePanel("jira")}
            extra={data.jira.status === "ok" && data.jira.url ? (
              <Button
                variant="link"
                size="sm"
                className="jira-link h-auto px-0"
                render={(
                  <a
                    href={data.jira.url}
                    target="_blank"
                    rel="noreferrer"
                    onClick={(event) => event.stopPropagation()}
                  />
                )}
              >Открыть проект <ExternalLink aria-hidden="true" /></Button>
            ) : null}
          >
            <JiraContent jira={data.jira} />
          </CollapsiblePanel>
        </section>
      )}
    </main>
  );
}
