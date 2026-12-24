import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import ActivitiesPage from "./ActivitiesPage";
import { api } from "../api";
import type { ActivitiesData } from "../types";

vi.mock("../api", () => ({
  api: { activities: vi.fn() },
}));

const activitiesMock = vi.mocked(api.activities);

const DATA: ActivitiesData = {
  date: "2026-12-16",
  timezone: "Europe/Moscow",
  generated_at: "2026-12-16T08:00:00+00:00",
  calendar: {
    status: "ok",
    calendars: [
      {
        calendar: 1,
        name: "Лев активности",
        type: "caldav",
        status: "ok",
        events_count: 1,
        error: null,
      },
    ],
    events: [
      {
        uid: "event-1",
        calendar: "Лев активности",
        summary: "Программирование",
        date: "2026-12-16",
        start: "17:00",
        end: "17:50",
        end_date: "2026-12-16",
        all_day: false,
        location: "Онлайн",
        description: "Персональный урок",
        repeated: true,
        attendees_count: 0,
      },
    ],
  },
  todoist: {
    status: "ok",
    tasks_count: 1,
    tasks: [
      {
        id: "task-1",
        content: "Подготовить отчёт",
        description: "Черновик",
        project: "Семья",
        priority: "p2",
        labels: ["family"],
        due: "2026-12-16",
        due_time: null,
        url: "https://app.todoist.com/app/task/task-1",
      },
    ],
    error: null,
  },
  jira: {
    status: "ok",
    project_name: "Разработка ассистента техподдержки",
    project_key: "TSA",
    total: 13,
    done: 7,
    open: 6,
    url: "https://example.atlassian.net/browse/TSA",
    error: null,
  },
};

function panel(title: string): HTMLElement {
  const heading = screen.getByRole("heading", { name: title });
  const region = heading.closest(".activity-panel");
  if (!(region instanceof HTMLElement)) throw new Error(`Панель «${title}» не найдена`);
  return region;
}

function toggle(title: string): HTMLElement {
  return within(panel(title)).getByRole("button", { name: new RegExp(title) });
}

describe("ActivitiesPage", () => {
  beforeEach(() => {
    activitiesMock.mockResolvedValue(DATA);
  });

  it("показывает три развёрнутые панели с данными источников", async () => {
    render(<ActivitiesPage />);

    expect(await screen.findByText("Программирование")).toBeInTheDocument();
    for (const title of ["Яндекс.Календарь", "Задачи Todoist", "Jira"]) {
      expect(panel(title)).not.toHaveClass("collapsed");
      expect(toggle(title)).toHaveAttribute("aria-expanded", "true");
    }
    expect(screen.getByText("Подготовить отчёт")).toBeInTheDocument();
    expect(screen.getByText("Разработка ассистента техподдержки")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Выполнено 7 из 13 задач (54%), не закрыто 6" })).toBeInTheDocument();
  });

  it("использует coss-карточки, кнопки и бейджи", async () => {
    render(<ActivitiesPage />);
    await screen.findByText("Программирование");

    for (const title of ["Яндекс.Календарь", "Задачи Todoist", "Jira"]) {
      expect(panel(title)).toHaveAttribute("data-slot", "card");
      expect(toggle(title)).toHaveAttribute("data-slot", "collapsible-trigger");
    }
    for (const title of ["Яндекс.Календарь", "Задачи Todoist"]) {
      expect(within(panel(title)).getByText("1")).toHaveAttribute("data-slot", "badge");
    }
    expect(screen.getByRole("link", { name: /Открыть проект/ })).toHaveAttribute("data-slot", "button");
    expect(screen.getByRole("button", { name: "Обновить" })).toHaveAttribute("data-slot", "button");
  });

  it("показывает статистику Jira круговым графиком с легендой", async () => {
    render(<ActivitiesPage />);
    await screen.findByText("Разработка ассистента техподдержки");

    const jira = panel("Jira");
    expect(within(jira).getByRole("img", { name: "Выполнено 7 из 13 задач (54%), не закрыто 6" })).toBeInTheDocument();
    expect(within(jira).getByText("54%")).toBeInTheDocument();
    expect(jira.querySelector(".jira-donut-done")).toBeInTheDocument();
    expect(jira.querySelector(".jira-chart-legend")?.textContent).toContain("Выполнено7");
    expect(jira.querySelector(".jira-chart-legend")?.textContent).toContain("Не закрыто6");
    expect(jira.querySelector(".jira-chart-legend")?.textContent).toContain("Всего задач13");
    expect(jira.querySelector(".jira-progress")).not.toBeInTheDocument();
  });

  it("сворачивает и разворачивает панель кликом по заголовку", async () => {
    const user = userEvent.setup();
    render(<ActivitiesPage />);
    await screen.findByText("Программирование");

    const region = panel("Яндекс.Календарь");
    const body = region.querySelector("#calendar-body");

    await user.click(within(region).getByRole("heading", { name: "Яндекс.Календарь" }));

    expect(region).toHaveClass("collapsed");
    expect(body).toHaveAttribute("hidden");
    expect(toggle("Яндекс.Календарь")).toHaveAttribute("aria-expanded", "false");
    expect(within(region).getByText("1")).toBeInTheDocument();

    await user.click(within(region).getByRole("heading", { name: "Яндекс.Календарь" }));

    expect(region).not.toHaveClass("collapsed");
    expect(body).not.toHaveAttribute("hidden");
    expect(toggle("Яндекс.Календарь")).toHaveAttribute("aria-expanded", "true");
  });

  it("кнопка-шеврон переключает панель ровно один раз", async () => {
    const user = userEvent.setup();
    render(<ActivitiesPage />);
    await screen.findByText("Программирование");

    await user.click(toggle("Задачи Todoist"));

    expect(panel("Задачи Todoist")).toHaveClass("collapsed");

    await user.click(toggle("Задачи Todoist"));

    expect(panel("Задачи Todoist")).not.toHaveClass("collapsed");
  });

  it("сохраняет состояние в localStorage и восстанавливает его при повторном открытии", async () => {
    const user = userEvent.setup();
    const first = render(<ActivitiesPage />);
    await screen.findByText("Программирование");

    await user.click(toggle("Jira"));

    expect(JSON.parse(localStorage.getItem("activities.panels.v1") ?? "{}")).toEqual({
      calendar: true,
      todoist: true,
      jira: false,
    });

    first.unmount();
    render(<ActivitiesPage />);
    await screen.findByText("Программирование");

    expect(panel("Jira")).toHaveClass("collapsed");
    expect(panel("Яндекс.Календарь")).not.toHaveClass("collapsed");
  });

  it("при повреждённом localStorage показывает все панели развёрнутыми", async () => {
    localStorage.setItem("activities.panels.v1", "{не json");
    render(<ActivitiesPage />);

    await screen.findByText("Программирование");

    for (const title of ["Яндекс.Календарь", "Задачи Todoist", "Jira"]) {
      expect(panel(title)).not.toHaveClass("collapsed");
    }
  });

  it("переключает панель с клавиатуры по Enter и Space", async () => {
    const user = userEvent.setup();
    render(<ActivitiesPage />);
    await screen.findByText("Программирование");

    const control = toggle("Яндекс.Календарь");
    control.focus();

    await user.keyboard("{Enter}");
    expect(control).toHaveAttribute("aria-expanded", "false");

    await user.keyboard(" ");
    expect(control).toHaveAttribute("aria-expanded", "true");
  });

  it("не перезапрашивает данные при сворачивании", async () => {
    const user = userEvent.setup();
    render(<ActivitiesPage />);
    await screen.findByText("Программирование");

    await user.click(toggle("Яндекс.Календарь"));
    await user.click(toggle("Задачи Todoist"));
    await user.click(toggle("Jira"));

    expect(activitiesMock).toHaveBeenCalledTimes(1);
  });

  it("не теряет содержимое после сворачивания и разворачивания", async () => {
    const user = userEvent.setup();
    render(<ActivitiesPage />);
    await screen.findByText("Подготовить отчёт");

    await user.click(toggle("Задачи Todoist"));
    await user.click(toggle("Задачи Todoist"));

    expect(screen.getByText("Подготовить отчёт")).toBeInTheDocument();
    expect(screen.getByText("Черновик")).toBeInTheDocument();
  });

  it("не переключает панель Jira при переходе по ссылке на проект", async () => {
    const user = userEvent.setup();
    render(<ActivitiesPage />);
    await screen.findByText("Разработка ассистента техподдержки");

    const link = screen.getByRole("link", { name: /Открыть проект/ });
    link.addEventListener("click", (event) => event.preventDefault());
    await user.click(link);

    expect(panel("Jira")).not.toHaveClass("collapsed");
  });

  it("показывает ошибку загрузки без панелей и не падает", async () => {
    activitiesMock.mockRejectedValue(new Error("Сервис активностей временно недоступен"));
    render(<ActivitiesPage />);

    expect(await screen.findByText("Сервис активностей временно недоступен")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Jira" })).not.toBeInTheDocument();
    expect(screen.queryByText("Программирование")).not.toBeInTheDocument();
  });
});
