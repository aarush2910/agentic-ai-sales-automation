export type Lead = {
  id: string;
  company_name: string;
  email: string;
  status: string;
  outreach_allowed: boolean;
  contact_name?: string | null;
  country?: string | null;
  phone?: string | null;
  industry?: string | null;
  notes?: string | null;
  website?: string | null;
};
export type Page = { items: Lead[]; total: number; total_pages: number };
const base = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000/api/v1";
export async function api<T>(
  path: string,
  method = "GET",
  body?: object,
): Promise<T> {
  const res = await fetch(base.replace(/\/$/, "") + "/leads" + path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(12000),
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw Error(
      res.status === 409
        ? "This email is already registered."
        : data.errors?.[0]?.message ||
            data.message ||
            "Request failed (" + res.status + ")",
    );
  }
  return res.status === 204 ? (undefined as T) : res.json();
}
export const demo: Lead[] = [
  ["Maya Patel", "Verdant Foods", "India", "Food & beverage", "qualified"],
  ["Leo Jensen", "Northline", "Denmark", "Logistics", "new"],
  ["Sofia Costa", "Casa Verde", "Portugal", "Retail", "replied"],
  ["Noah Brooks", "Fieldwork", "Australia", "Agriculture", "contacted"],
  ["Amara Okafor", "Atlas Milling", "Nigeria", "Manufacturing", "new"],
  ["Kenji Sato", "Kumo Trading", "Japan", "Wholesale", "qualified"],
  ["Ava Reed", "Cedar & Co", "Canada", "Retail", "contacted"],
  ["Elena Rossi", "Oliva Foods", "Italy", "Food & beverage", "replied"],
  ["Sam Li", "Tidal Supply", "Singapore", "Logistics", "new"],
  ["Nina Shah", "Evergreen", "India", "Agriculture", "contacted"],
].map(([contact_name, company_name, country, industry, status], i) => ({
  id: String(i),
  contact_name,
  company_name,
  country,
  industry,
  status,
  email: contact_name.split(" ")[0].toLowerCase() + "@example.com",
  outreach_allowed: false,
}));
