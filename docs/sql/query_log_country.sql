-- query_log.country — the visitor's country, looked up from the request's IP address on the
-- server (backend/volatility_explainer/analytics/geo.py, DB-IP's local country database). The IP
-- address itself is never stored or logged; only the two-letter code reaches this table.
--
-- ORDER MATTERS: run this in the Supabase SQL editor BEFORE deploying the backend that sends
-- the field. Until the column exists Supabase rejects every usage-log row, and on Cloud Run
-- the logger's local fallback file does not survive an instance restart.
--
-- Values: ISO 3166-1 alpha-2, e.g. 'SG', 'US', 'GB'.
--         NULL = unknown (private address, no database in the image, no match) or the row
--         predates the column.


-- ── Migration ───────────────────────────────────────────────────────────────

alter table public.query_log
  add column if not exists country text;

comment on column public.query_log.country is
  'Visitor country (ISO 3166-1 alpha-2) from the request IP; the IP itself is never stored. NULL = unknown or row predates the column.';

-- Make the API layer pick up the new column immediately.
notify pgrst, 'reload schema';

-- Verify — expect one row, data_type text.
select column_name, data_type
from information_schema.columns
where table_schema = 'public' and table_name = 'query_log'
  and column_name = 'country';


-- ── Reporting (assumes Supabase's default created_at column) ─────────────────

-- Runs per country, last 30 days.
select coalesce(country, '(unknown)') as country, count(*) as runs
from public.query_log
where created_at > now() - interval '30 days'
group by 1
order by runs desc;


-- ── Rollback — revert the backend FIRST, or every insert starts failing ─────────
-- alter table public.query_log drop column if exists country;
