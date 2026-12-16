import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { formatDate } from "../format";
import type { ActivitiesData, CalendarEvent, JiraSummary, TodoTask } from "../types";

function longDate(value: string): string {
  const formatted = new Intl.DateTimeFormat("ru-RU", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(new Date(`${value}T12:00:00`));
  return formatted.charAt(0).toUpperCase() + formatted.slice(1);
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
        <span className={`priority priority-${task.priority}`}>{task.priority}</span>
        <h3>{task.content}</h3>
      </div>
      <div className="task-meta">
        <span>{task.project}</span>
        <span>{task.due_time ? `Сегодня, ${task.due_time}` : "Сегодня, без времени"}</span>
      </div>
      {task.description && <p className="task-description">{task.description}</p>}
      <div className="task-footer">
        <div className="task-labels">
          {task.labels.map((label) => <span key={label}>#{label}</span>)}
        </div>
        <a href={task.url} target="_blank" rel="noreferrer">Открыть в Todoist ↗</a>
      </div>
    </article>
  );
}

function JiraPanel({ jira }: { jira: JiraSummary }) {
  const share = jira.total > 0 ? Math.round((jira.done / jira.total) * 100) : 0;
  return (
    <section className="activity-panel jira-panel" aria-label="Jira">
      <div className="activity-panel-heading">
        <div>
          <div className="eyebrow">Трекер</div>
          <h2>Jira</h2>
        </div>
        {jira.status === "ok" && jira.url && (
          <a className="jira-link" href={jira.url} target="_blank" rel="noreferrer">
            Открыть проект ↗
          </a>
        )}
      </div>

      {jira.status === "error" && <div className="inline-error">{jira.error}</div>}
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
          <div className="jira-numbers">
            <div>
              <strong>{jira.total}</strong>
              <span>всего задач</span>
            </div>
            <div className="jira-done">
              <strong>{jira.done}</strong>
              <span>выполнено</span>
            </div>
            <div className="jira-open">
              <strong>{jira.open}</strong>
              <span>не закрыто</span>
            </div>
          </div>
          <div className="jira-progress" aria-label={`Выполнено ${share}% задач проекта`}>
            <div className="jira-progress-track">
              <div className="jira-progress-value" style={{ width: `${share}%` }} />
            </div>
            <span>{share}% готово</span>
          </div>
        </div>
      )}
    </section>
  );
}

export default function ActivitiesPage() {
  const [data, setData] = useState<ActivitiesData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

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
        <button className="refresh-button" onClick={load} disabled={loading}>
          {loading ? <span className="spinner" /> : <span aria-hidden="true">↻</span>}
          {loading ? "Обновляем…" : "Обновить"}
        </button>
      </section>

      {error && <div className="error-banner action-error">{error}</div>}
      {loading && !data && <div className="activities-loading">Получаем события календарей и задачи Todoist…</div>}

      {data && (
        <section className="today-block" aria-label="Сегодня">
          <section className="stats-grid activities-stats" aria-label="Сводка дня">
            <div><span className="stat-label">События</span><strong>{data.calendar.events.length}</strong><small>в календарях на сегодня</small></div>
            <div><span className="stat-label">Задачи</span><strong>{data.todoist.tasks_count}</strong><small>на сегодня в Todoist</small></div>
            <div><span className="stat-label">Календари</span><strong>{data.calendar.calendars.length}</strong><small>{data.calendar.status === "partial" ? "часть недоступна" : "проверено"}</small></div>
            <div><span className="stat-label">Ошибки источников</span><strong className={sourceErrors ? "danger-text" : ""}>{sourceErrors}</strong><small>{sourceErrors ? "данные могут быть неполными" : "все источники доступны"}</small></div>
          </section>

          <div className="activities-meta">
            <span>Часовой пояс: {data.timezone}</span>
            <span>Обновлено: {formatDate(data.generated_at)}</span>
          </div>

          <div className="activities-grid">
            <section className="activity-panel">
              <div className="activity-panel-heading">
                <div><div className="eyebrow">Расписание</div><h2>Яндекс.Календарь</h2></div>
                <span>{data.calendar.events.length}</span>
              </div>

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
            </section>

            <section className="activity-panel">
              <div className="activity-panel-heading">
                <div><div className="eyebrow">План на день</div><h2>Задачи Todoist</h2></div>
                <span>{data.todoist.tasks_count}</span>
              </div>

              {data.todoist.status === "error" && <div className="inline-error">{data.todoist.error}</div>}
              <div className="activity-cards">
                {data.todoist.tasks.map((task) => <TaskCard key={task.id} task={task} />)}
                {data.todoist.tasks.length === 0 && (
                  <div className="activity-empty">
                    <strong>Задач на сегодня нет</strong>
                    <p>{data.todoist.status === "not_configured" ? "Todoist не настроен." : "Активные задачи со сроком на сегодня не найдены."}</p>
                  </div>
                )}
              </div>
            </section>
          </div>

          <JiraPanel jira={data.jira} />
        </section>
      )}
    </main>
  );
}
