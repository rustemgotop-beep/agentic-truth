import { useEffect, useState } from "react";
export const base = "/api/v1/";
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}
export function errorText(error: unknown) {
  return error instanceof Error ? error.message : "Ошибка соединения.";
}
export async function api<T>(
  path: string,
  method = "GET",
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const json = body !== undefined && !(body instanceof FormData);
  let response;
  try {
    response = await fetch(base + path, {
      method,
      signal,
      cache: "no-store",
      headers: json ? { "Content-Type": "application/json" } : {},
      body: json ? JSON.stringify(body) : (body as FormData | undefined),
    });
  } catch {
    throw new ApiError("Сеть недоступна. Проверьте соединение.", 0);
  }
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data?.detail;
    const fallback: Record<number, string> = {
      401: "Проверьте данные для входа.",
      409: "Конфликт данных.",
      413: "Запрос слишком большой. Уменьшите PDF.",
      422: "Проверьте введённые данные.",
      429: "Очередь заполнена. Повторите позже.",
    };
    const msg =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
          ? detail
              .map((e) => e.loc?.slice(1).join(".") + " — " + e.msg)
              .join(", ")
          : fallback[response.status] || "Не удалось выполнить запрос.";
    throw new ApiError(msg + " (" + response.status + ")", response.status);
  }
  if (!data)
    throw new ApiError("Сервер вернул некорректный ответ.", response.status);
  return data;
}

export function useData<T>(path: string | null, version = 0) {
  const [tick, setTick] = useState(0);
  const [state, set] = useState<{ path: string; data?: T; error?: string }>();
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    const update = (s: { data?: T; error?: string }) => {
      if (!controller.signal.aborted) set({ path, ...s });
    };
    api<T>(path, "GET", undefined, controller.signal)
      .then((data) => update({ data }))
      .catch((e) => update({ error: errorText(e) }));
    return () => controller.abort();
  }, [path, version, tick]);
  return {
    ...(state?.path === path ? state : {}),
    reload: () => setTick((t) => t + 1),
  };
}
