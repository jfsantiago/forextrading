-- Run this once by hand in the Supabase SQL editor (same project as
-- AutoTrading — SUPABASE_DB_URL is the same connection string, these
-- tables just use an fx_ prefix to avoid colliding with AutoTrading's own
-- bot_state/closed_trades tables in the same database).

-- Singleton row: runtime-adjustable scheduling + kill switch for
-- `forextrading scheduled-run`, read/written by the scheduled job and the
-- Telegram bot — never by code redeploys. Self-creates with safe defaults
-- (bot disabled, 60-minute interval) on first use.
--
-- No fx_closed_trades / fx_open_position_tracking tables, unlike
-- AutoTrading: Capital.com's own GET /positions and
-- GET /history/transactions are the live source of truth for both open
-- positions and realized PnL history, so there's nothing to duplicate
-- locally (see execution/positions.py and telegram_bot.py's /history).
create table if not exists fx_bot_state (
    id                    int primary key default 1,
    bot_enabled           boolean not null default false,
    run_interval_minutes  int not null default 60,
    last_run_at           timestamptz,
    leverage              int,
    position_size_pct     double precision,
    take_profit_margin_pct double precision,
    constraint fx_bot_state_singleton check (id = 1)
);
