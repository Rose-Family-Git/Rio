-- Current weekly km for week 1 (MB7). Nullable.
-- The four season inputs stay the key. This column carries the Start distance
-- when the plan row is saved. The plan jsonb stores the same number.
-- Safe to run more than once. Run this in the SQL editor after 031.
-- Until it has been run, the distance still lives on the plan jsonb.
-- 004 stays unused. 024 through 027 stay reserved.

alter table public.plans
  add column if not exists weekly_km numeric;

alter table public.plans
  drop constraint if exists plans_weekly_km;

alter table public.plans
  add constraint plans_weekly_km check (
    weekly_km is null
    or (
      weekly_km >= 1
      and weekly_km <= 200
      and weekly_km = round(weekly_km, 1)
    )
  );

alter table public.plans enable row level security;

revoke all on table public.plans from public;
revoke all on table public.plans from anon;

grant select, insert, update, delete on table public.plans to authenticated;
grant all on table public.plans to service_role;
