export const number = (value: number, digits = 2) => value.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
export const money = (value: number) => `PKR ${number(value)}`;
export const dateLabel = (date: string) => new Date(`${date}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
export const hourLabel = (hour: number) => `${String(hour).padStart(2, "0")}:00`;
export async function fetchJSON<T>(url: string, signal?: AbortSignal): Promise<T> {
  const deadline = AbortSignal.timeout(35000);
  const response = await fetch(url, { signal: signal ? AbortSignal.any([signal, deadline]) : deadline, cache: "no-store" });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : `Request failed (${response.status}). Check the selection and try again.`);
  }
  return response.json();
}
export function downloadCSV(rows: object[], filename: string) {
  if (!rows.length) return;
  const keys = Object.keys(rows[0]);
  const escape = (value: unknown) => `"${String(value ?? "").replaceAll('"', '""')}"`;
  const csv = [keys.join(","), ...rows.map(row => keys.map(key => escape((row as Record<string, unknown>)[key])).join(","))].join("\r\n");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8;" }));
  const a = document.createElement("a"); a.href = url; a.download = filename; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
