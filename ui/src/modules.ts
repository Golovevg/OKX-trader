export const modules = [
  { id: "research", title: "Исследования", description: "Эксперименты, бэктесты и сравнение результатов." },
  { id: "strategies", title: "Стратегии", description: "Библиотека алгоритмов, параметры и версии." },
  { id: "builder", title: "Конструктор", description: "Комбинации сигналов, веса и фильтры." },
  { id: "portfolio", title: "Портфели", description: "Распределение капитала и совокупный риск." },
  { id: "data", title: "Данные", description: "Исторические котировки и контроль качества." },
  { id: "trading", title: "Торговля", description: "Позиции, сделки и журнал решений." },
  { id: "settings", title: "Настройки торговли", description: "Черновик распределения капитала и рыночных лимитов." },
  { id: "system", title: "Система", description: "Состояние компонентов и версии." },
] as const;
export type ModuleId = typeof modules[number]["id"];
export function route(hash: string): ModuleId {
  const id = hash.replace(/^#\/?/, "");
  return modules.find(m => m.id === id)?.id ?? "research";
}
