import { useState, useEffect, useRef } from "react";
import ThemeButton from "../../components/layout/ThemeButton";
import {
  Layers,
  Users,
  Plus,
  Search,
  RefreshCw,
  ChevronRight,
  ChevronLeft,
  Trash2,
  X,
  Database,
  FlaskConical,
  ArrowUpRight,
  Globe2,
} from "lucide-react";
import { api, demo, type Lead, type Page } from "./leads";

const empty: Page = { items: [], total: 0, total_pages: 0 };
const fields = {
  company_name: "Company",
  email: "Email",
  contact_name: "Contact name",
  phone: "Phone",
  country: "Country",
  industry: "Industry",
  website: "Website",
  notes: "Notes",
} as const;
const labels = (s: string) => s.replaceAll("_", " ");
const views = ["new", "contacted", "replied", "qualified"];
export default function LeadsPage() {
  const [live, setLive] = useState(import.meta.env.VITE_API_URL !== undefined);
  const [rows, setRows] = useState(demo);
  const [page, setPage] = useState(1);
  const [data, setData] = useState(empty);
  const [tick, reload] = useState(0);
  const [error, setError] = useState("");
  const [loading, load] = useState(true);
  const [query, search] = useState("");
  const [filter, select] = useState("");
  const [lead, edit] = useState<Lead | null>(null);
  const [problem, warn] = useState("");
  const [busy, wait] = useState(false);
  const [confirm, ask] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  function refresh() {
    load(true);
    setError("");
    setData(empty);
    reload((n) => n + 1);
  }
  useEffect(() => {
    let active = true;

    const task = live
      ? api<Page>("?page=" + page + "&limit=20")
      : Promise.resolve({ items: rows, total: rows.length, total_pages: 1 });
    task
      .then((v) => {
        if (active) {
          if (page > 1 && !v.items.length) setPage(page - 1);
          else setData(v);
        }
      })
      .catch((e) => {
        if (active)
          setError(
            e.message + " — Check FastAPI and your development organization.",
          );
      })
      .finally(() => {
        if (active) load(false);
      });
    return () => {
      active = false;
    };
  }, [live, page, rows, tick]);
  const visible = data.items.filter(
    (l) =>
      (!filter || filter === l.status) &&
      [l.contact_name, l.company_name, l.email, l.country, l.industry]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  function reset() {
    select("");
    search("");
  }
  async function open(l?: Lead) {
    if (busy) return;
    wait(true);
    warn("");
    ask(false);
    try {
      edit(
        l
          ? live
            ? await api<Lead>("/" + l.id)
            : l
          : {
              id: "",
              company_name: "",
              email: "",
              status: "new",
              outreach_allowed: false,
            },
      );
      dialog.current?.showModal();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      wait(false);
    }
  }
  async function save(form: HTMLFormElement) {
    if (!lead || busy) return;
    const patch: Record<string, string | null> = {};
    for (const [k, v] of new FormData(form)) {
      const value = String(v).trim();
      if (!lead.id || value !== (lead[k as keyof Lead] ?? ""))
        patch[k] = value || null;
    }
    if (!confirm && !Object.keys(patch).length) {
      warn("Change at least one field.");
      return;
    }
    if (!confirm && !lead.id && (!patch.company_name || !patch.email)) {
      warn("Company and email are required.");
      return;
    }
    wait(true);
    warn("");
    try {
      if (live) {
        if (confirm) await api("/" + lead.id, "DELETE");
        else if (lead.id) await api("/" + lead.id, "PATCH", patch);
        else await api("", "POST", patch);
      } else {
        if (
          !lead.id &&
          rows.some((r) => r.email === patch.email?.toLowerCase())
        )
          throw Error("This email is already registered.");
        if (confirm) setRows(rows.filter((r) => r.id !== lead.id));
        else if (lead.id)
          setRows(rows.map((r) => (r.id === lead.id ? { ...r, ...patch } : r)));
        else
          setRows([
            {
              ...lead,
              ...patch,
              id: crypto.randomUUID(),
              email: patch.email!.toLowerCase(),
            },
            ...rows,
          ]);
      }
      if (!lead.id) setPage(1);
      reset();
      refresh();
      dialog.current?.close();
      edit(null);
    } catch (e) {
      warn((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <>
      <aside>
        <strong>
          <Layers /> Sales Agent
        </strong>
        <small>Workspace</small>
        <button className={!filter ? "active" : ""} onClick={reset}>
          <Users /> All leads <b>{data.total}</b>
        </button>
        <small>{live ? "On this page" : "Lead stages"}</small>
        {[...new Set([...views, ...data.items.map((x) => x.status)])].map(
          (s) => (
            <button
              key={s}
              className={filter === s ? "active" : ""}
              onClick={() => select(s)}
            >
              <i className={s} />
              {labels(s)}
              <b>{data.items.filter((x) => x.status === s).length}</b>
            </button>
          ),
        )}
        <footer>
          <small>Data source</small>
          <button
            disabled={busy}
            onClick={() => {
              refresh();
              setLive(!live);
              reset();
              setPage(1);
            }}
          >
            {live ? <Database /> : <FlaskConical />}
            {live ? "Local API" : "Demo data"}
            <RefreshCw style={{ marginLeft: "auto" }} />
          </button>
          <p>{live ? "Switch to demo data" : "Switch to local API"}</p>
        </footer>
      </aside>
      <main>
        <header>
          Workspace <ChevronRight /> <strong>Leads</strong>
          <span>{live ? "Local API" : "Demo · resets on reload"}</span>
          <ThemeButton />
        </header>
        <section>
          <div className="title">
            <div>
              <h1 className="font-bold">Leads</h1>
              <p>Manage contacts and track sales conversations.</p>
            </div>
            <button
              className="primary"
              disabled={busy || loading || !!error}
              onClick={() => open()}
            >
              <Plus /> Add lead
            </button>
          </div>
          <div className="grid grid-cols-2 gap-3 mt-6 lg:grid-cols-4">
            {views.map((stage) => (
              <button
                key={stage}
                aria-pressed={filter === stage}
                onClick={() => select(filter === stage ? "" : stage)}
                className="stat flex justify-between border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
              >
                <span className={"badge " + stage}>
                  <i />
                  {stage}
                </span>
                <strong className="text-xl">
                  {loading
                    ? "…"
                    : data.items.filter((l) => l.status === stage).length}
                </strong>
              </button>
            ))}
          </div>
          {live && (
            <p className="text-xs mt-2">
              Stage counts and search apply to this page.
            </p>
          )}
          <div className="panel">
            <div className="tools">
              <Search />
              <input
                aria-label="Search leads"
                type="search"
                placeholder={live ? "Search this page…" : "Search leads…"}
                value={query}
                onChange={(e) => search(e.target.value)}
              />
              <button
                title="Refresh"
                disabled={busy || loading}
                onClick={() => refresh()}
              >
                <RefreshCw />
              </button>
            </div>
            {error ? (
              <article role="alert">{error}</article>
            ) : loading ? (
              <article>Loading leads…</article>
            ) : !visible.length ? (
              <article>
                No matching leads.{" "}
                <button onClick={reset}>Clear filters</button>
              </article>
            ) : (
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      {["Contact", "Company", "Country", "Stage", ""].map(
                        (h) => (
                          <th key={h}>{h}</th>
                        ),
                      )}
                    </tr>
                  </thead>
                  <tbody>
                    {visible.map((l, j) => (
                      <tr key={l.id} onClick={() => open(l)}>
                        <td>
                          <button disabled={busy}>
                            <em className={"v" + (j % 4)}>
                              {(l.contact_name || l.company_name)
                                .split(" ")
                                .map((x) => x[0])
                                .join("")
                                .slice(0, 2)}
                            </em>
                            <div>
                              {l.contact_name || l.company_name}
                              <p>{l.email}</p>
                            </div>
                          </button>
                        </td>
                        <td>
                          {l.company_name}
                          <p>{l.industry}</p>
                        </td>
                        <td>
                          <div className="country">
                            <Globe2 />
                            {l.country || "—"}
                          </div>
                        </td>
                        <td>
                          <span className={"badge " + l.status}>
                            <i />
                            {labels(l.status)}
                          </span>
                        </td>
                        <td>
                          <ArrowUpRight />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <div className="bottom">
              {visible.length} shown · {data.total} total <div />
              <button
                disabled={loading || page === 1}
                aria-label="Previous"
                onClick={() => {
                  reset();
                  refresh();
                  setPage(page - 1);
                }}
              >
                <ChevronLeft />
              </button>
              Page {page} of {data.total_pages || 1}
              <button
                disabled={loading || page >= data.total_pages}
                aria-label="Next"
                onClick={() => {
                  reset();
                  refresh();
                  setPage(page + 1);
                }}
              >
                <ChevronRight />
              </button>
            </div>
          </div>
        </section>
      </main>
      <dialog
        ref={dialog}
        onCancel={(e) => {
          if (busy) e.preventDefault();
        }}
        onClose={() => edit(null)}
      >
        {lead && (
          <form
            key={lead.id}
            onSubmit={(e) => {
              e.preventDefault();
              save(e.currentTarget);
            }}
          >
            <div className="title">
              <h2>
                {confirm
                  ? "Remove lead?"
                  : lead.id
                    ? "Lead details"
                    : "Add lead"}
              </h2>
              <button
                type="button"
                aria-label="Close"
                disabled={busy}
                onClick={() => dialog.current?.close()}
              >
                <X />
              </button>
            </div>
            <p>
              {live
                ? "Local API · changes affect your database"
                : "Demo · changes last until reload"}
            </p>
            {confirm ? (
              <article>
                {lead.email} will be removed from active leads.{" "}
                {live ? "Its email will stay reserved." : ""}
              </article>
            ) : (
              <fieldset disabled={busy}>
                {(Object.keys(fields) as (keyof typeof fields)[]).map((k) => {
                  const required = k === "company_name" || k === "email";
                  return (
                    <label key={k}>
                      {fields[k]}
                      {required && !lead.id ? " *" : ""}
                      <input
                        type={k === "email" ? "email" : "text"}
                        required={required}
                        disabled={required && !!lead.id}
                        name={k}
                        defaultValue={lead[k] ?? ""}
                      />
                    </label>
                  );
                })}
              </fieldset>
            )}
            {problem && <p role="alert">{problem}</p>}
            <div className="title">
              {lead.id ? (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    ask(!confirm);
                    warn("");
                  }}
                >
                  {!confirm && <Trash2 />}
                  {confirm ? "Cancel" : "Remove"}
                </button>
              ) : (
                <div />
              )}
              <button disabled={busy} className="primary">
                {busy
                  ? "Saving…"
                  : confirm
                    ? "Confirm removal"
                    : lead.id
                      ? "Save changes"
                      : "Create lead"}
              </button>
            </div>
          </form>
        )}
      </dialog>
    </>
  );
}
