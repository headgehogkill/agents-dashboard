import { useEffect, useMemo, useState } from "react";
import type { MouseEvent } from "react";
import { AlertCircle, House, Play } from "lucide-react";
import { api } from "./api";
import { formatDate, statusLabels } from "./format";
import RunDetail from "./components/RunDetail";
import ActivitiesPage from "./pages/ActivitiesPage";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import type { Agent, DigestKind, Run } from "./types";

function shortId(id: string) {
  return id.slice(0, 8);
}

type Page = "dashboard" | "activities";

function pageFromLocation(): Page {
  return window.location.pathname.startsWith("/activities") ? "activities" : "dashboard";
}

export default function App() {
  const [page, setPage] = useState<Page>(pageFromLocation);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedRun, setSelectedRun] = useState<Run | null>(null);
  const [kind, setKind] = useState<DigestKind>("morning");
  const [starting, setStarting] = useState(false);
  const [actionError, setActionError] = useState("");
  const [connected, setConnected] = useState(true);

  useEffect(() => {
    const handlePopState = () => setPage(pageFromLocation());
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  useEffect(() => {
    api.agents().then(setAgents).catch(() => setConnected(false));
  }, []);

  useEffect(() => {
    if (page !== "dashboard") return;
    let stopped = false;
    let timer: number | undefined;

    async function poll() {
      try {
        const nextRuns = await api.runs();
        if (stopped) return;
        setRuns(nextRuns);
        setSelectedId((current) => current || nextRuns[0]?.id || null);
        if (selectedId) {
          const detailed = await api.run(selectedId);
          if (stopped || detailed.id !== selectedId) return;
          setSelectedRun(detailed);
        }
        setConnected(true);
      } catch {
        if (!stopped) setConnected(false);
      } finally {
        if (!stopped) timer = window.setTimeout(poll, 2000);
      }
    }

    void poll();
    return () => {
      stopped = true;
      if (timer !== undefined) window.clearTimeout(timer);
    };
  }, [selectedId, page]);

  const agent = agents[0];
  const stats = useMemo(() => ({
    active: runs.filter((run) => run.status === "queued" || run.status === "running").length,
    completed: runs.filter((run) => run.status === "completed").length,
    failed: runs.filter((run) => run.status === "failed").length,
  }), [runs]);

  async function startRun() {
    setStarting(true);
    setActionError("");
    try {
      const run = await api.createDigest(kind);
      setRuns((current) => [run, ...current.filter((item) => item.id !== run.id)]);
      setSelectedId(run.id);
      setSelectedRun(run);
      setConnected(true);
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Не удалось запустить агента");
    } finally {
      setStarting(false);
    }
  }

  function selectRun(id: string) {
    setSelectedRun(null);
    setSelectedId(id);
  }

  function navigate(event: MouseEvent<HTMLAnchorElement>, path: string) {
    event.preventDefault();
    if (window.location.pathname !== path) {
      window.history.pushState({}, "", path);
    }
    setPage(pageFromLocation());
    window.scrollTo(0, 0);
  }

  return (
    <>
      <header className="topbar">
        <div className="topbar-left">
          <a className="brand" href="/" aria-label="Пульт агентов — главная" onClick={(event) => navigate(event, "/")}>
            <span className="brand-mark" aria-hidden="true"><i /><i /><i /></span>
            <span>Пульт агентов</span>
          </a>
          <nav className="topbar-nav" aria-label="Основная навигация">
            <Button
              variant={page === "dashboard" ? "secondary" : "ghost"}
              size="sm"
              className={page === "dashboard" ? "active" : ""}
              render={<a href="/" onClick={(event) => navigate(event, "/")} />}
            >Пульт агентов</Button>
            <Button
              variant={page === "activities" ? "secondary" : "ghost"}
              size="sm"
              className={page === "activities" ? "active" : ""}
              render={<a href="/activities" onClick={(event) => navigate(event, "/activities")} />}
            >Активности</Button>
          </nav>
        </div>
        <Badge variant="outline" className={`connection ${connected ? "online" : "offline"} border-0 bg-transparent px-0`}>
          <span />{connected ? "Локальный сервер" : "Нет связи с сервером"}
        </Badge>
      </header>

      {page === "activities" ? <ActivitiesPage /> : (
      <main className="page-shell">
        <section className="intro">
          <div>
            <div className="eyebrow">Рабочее пространство</div>
            <h1>Результаты под контролем.<br /><span>Агенты — в одном окне.</span></h1>
            <p>Запускайте сценарии, отслеживайте выполнение и изучайте результаты без переключения между инструментами.</p>
          </div>
          <Badge variant="outline" className="local-badge"><House aria-hidden="true" /> Только этот компьютер</Badge>
        </section>

        <Card className="agent-card !gap-0">
          <div className="agent-identity">
            <div className="agent-avatar" aria-hidden="true">ЛА</div>
            <div>
              <div className="agent-title-row">
                <h2>{agent?.name || "Личный ассистент"}</h2>
                <Badge variant="secondary" className={`availability ${agent?.available === false ? "unavailable" : ""}`}>
                  {agent?.available === false ? "Недоступен" : "Готов к запуску"}
                </Badge>
              </div>
              <p>{agent?.description || "Формирует утренние и вечерние сводки рабочего пространства."}</p>
              <div className="tags">
                <Badge variant="outline">Todoist</Badge>
                <Badge variant="outline">Markdown</Badge>
                <Badge variant="outline">Локальные файлы</Badge>
              </div>
            </div>
          </div>
          <div className="launch-controls">
            <div className="segmented" aria-label="Тип сводки">
              <Button variant="ghost" size="sm" aria-pressed={kind === "morning"} className={kind === "morning" ? "active" : ""} onClick={() => setKind("morning")}>Утренняя</Button>
              <Button variant="ghost" size="sm" aria-pressed={kind === "evening"} className={kind === "evening" ? "active" : ""} onClick={() => setKind("evening")}>Вечерняя</Button>
            </div>
            <Button className="primary-button h-auto" onClick={startRun} loading={starting} disabled={agent?.available === false}>
              {!starting && <Play className="size-3.5" aria-hidden="true" />}
              {starting ? "Запускаем…" : "Запустить агента"}
            </Button>
          </div>
        </Card>
        {actionError && (
          <Alert variant="error" className="action-error">
            <AlertCircle aria-hidden="true" />
            <AlertTitle>Не удалось запустить агента</AlertTitle>
            <AlertDescription>{actionError}</AlertDescription>
          </Alert>
        )}

        <Card className="stats-grid !gap-0 !py-0" aria-label="Статистика запусков">
          <div><span className="stat-label">Последние запуски</span><strong>{runs.length}</strong><small>до 50 записей</small></div>
          <div><span className="stat-label">Сейчас активны</span><strong>{stats.active}</strong><small>{stats.active ? "выполняются или в очереди" : "очередь свободна"}</small></div>
          <div><span className="stat-label">Успешно</span><strong>{stats.completed}</strong><small>из последних {runs.length}</small></div>
          <div><span className="stat-label">С ошибками</span><strong className={stats.failed ? "danger-text" : ""}>{stats.failed}</strong><small>{stats.failed ? "требуют внимания" : "ошибок не обнаружено"}</small></div>
        </Card>

        <Card className="workspace !gap-0 !py-0">
          <aside className="runs-panel">
            <div className="panel-heading"><div><div className="eyebrow">История</div><h2>Запуски</h2></div><Badge variant="secondary">{runs.length}</Badge></div>
            <div className="runs-list">
              {runs.length === 0 && <div className="list-empty">Запусков пока не было.<br />Сформируйте первую сводку.</div>}
              {runs.map((run) => (
                <Button
                  variant="ghost"
                  className={`run-item h-auto min-h-14 justify-start sm:h-auto ${selectedId === run.id ? "selected" : ""}`}
                  aria-pressed={selectedId === run.id}
                  key={run.id}
                  onClick={() => selectRun(run.id)}
                >
                  <span className={`run-status-dot dot-${run.status}`} />
                  <span className="run-item-content">
                    <strong>{run.params.kind === "evening" ? "Вечерняя сводка" : "Утренняя сводка"}</strong>
                    <small>{formatDate(run.created_at)} · {shortId(run.id)}</small>
                  </span>
                  <span className={`run-item-status text-${run.status}`}>{statusLabels[run.status]}</span>
                </Button>
              ))}
            </div>
          </aside>
          <div className="detail-panel"><RunDetail run={selectedRun} /></div>
        </Card>

        <footer>Данные хранятся в dashboard/data · Изменения Todoist и календарей этим сценарием не выполняются</footer>
      </main>
      )}
    </>
  );
}
