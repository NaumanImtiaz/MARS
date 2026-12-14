create extension if not exists pgcrypto;

create table if not exists public.virtual_accounts (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null unique references auth.users (id) on delete cascade,
    balance numeric(18, 2) not null default 100000.00 check (balance >= 0),
    realized_pnl numeric(18, 2) not null default 0,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

alter table public.virtual_accounts
    add column if not exists user_id uuid references auth.users (id) on delete cascade,
    add column if not exists balance numeric(18, 2) not null default 100000.00,
    add column if not exists realized_pnl numeric(18, 2) not null default 0,
    add column if not exists created_at timestamptz not null default now(),
    add column if not exists updated_at timestamptz not null default now();

create unique index if not exists virtual_accounts_user_id_key
    on public.virtual_accounts (user_id);

insert into public.virtual_accounts (user_id, balance)
select users.id, 100000.00
from auth.users as users
on conflict (user_id) do nothing;

create table if not exists public.virtual_positions (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    symbol text not null,
    quantity numeric(24, 8) not null default 0 check (quantity >= 0),
    average_entry_price numeric(18, 8) not null default 0,
    stop_loss numeric(18, 8),
    take_profit numeric(18, 8),
    exit_price numeric(18, 8),
    realized_pnl numeric(18, 2) not null default 0,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (user_id, symbol)
);

alter table public.virtual_positions
    add column if not exists user_id uuid references auth.users (id) on delete cascade,
    add column if not exists symbol text,
    add column if not exists quantity numeric(24, 8) not null default 0,
    add column if not exists average_entry_price numeric(18, 8) not null default 0,
    add column if not exists stop_loss numeric(18, 8),
    add column if not exists take_profit numeric(18, 8),
    add column if not exists exit_price numeric(18, 8),
    add column if not exists realized_pnl numeric(18, 2) not null default 0,
    add column if not exists created_at timestamptz not null default now(),
    add column if not exists updated_at timestamptz not null default now();

create unique index if not exists virtual_positions_user_symbol_key
    on public.virtual_positions (user_id, symbol);

create table if not exists public.virtual_orders (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    symbol text not null,
    side text not null check (side in ('buy', 'sell')),
    quantity numeric(24, 8) not null check (quantity > 0),
    price numeric(18, 8) not null check (price > 0),
    stop_loss numeric(18, 8),
    take_profit numeric(18, 8),
    exit_price numeric(18, 8),
    realized_pnl numeric(18, 2) not null default 0,
    created_at timestamptz not null default now()
);

alter table public.virtual_orders
    add column if not exists user_id uuid references auth.users (id) on delete cascade,
    add column if not exists symbol text,
    add column if not exists side text,
    add column if not exists quantity numeric(24, 8),
    add column if not exists price numeric(18, 8),
    add column if not exists stop_loss numeric(18, 8),
    add column if not exists take_profit numeric(18, 8),
    add column if not exists exit_price numeric(18, 8),
    add column if not exists realized_pnl numeric(18, 2) not null default 0,
    add column if not exists created_at timestamptz not null default now();

create table if not exists public.user_broker_configs (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null unique references auth.users (id) on delete cascade,
    mode text not null default 'virtual' check (mode in ('virtual', 'alpaca_paper', 'alpaca_live')),
    encrypted_api_key text,
    encrypted_api_secret text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

alter table public.user_broker_configs
    add column if not exists user_id uuid references auth.users (id) on delete cascade,
    add column if not exists mode text not null default 'virtual',
    add column if not exists encrypted_api_key text,
    add column if not exists encrypted_api_secret text,
    add column if not exists created_at timestamptz not null default now(),
    add column if not exists updated_at timestamptz not null default now();

alter table public.user_broker_configs alter column mode set default 'virtual';
alter table public.user_broker_configs drop constraint if exists user_broker_configs_mode_check;
update public.user_broker_configs set mode = 'alpaca_paper' where mode = 'paper';
update public.user_broker_configs set mode = 'alpaca_live' where mode = 'live';
alter table public.user_broker_configs
    add constraint user_broker_configs_mode_check
    check (mode in ('virtual', 'alpaca_paper', 'alpaca_live'));

create unique index if not exists user_broker_configs_user_id_key
    on public.user_broker_configs (user_id);

alter table public.virtual_accounts enable row level security;
alter table public.virtual_positions enable row level security;
alter table public.virtual_orders enable row level security;
alter table public.user_broker_configs enable row level security;

grant usage on schema public to anon, authenticated, service_role;
grant select, insert, update, delete on table public.user_broker_configs to authenticated, service_role;

drop policy if exists "Users can view their virtual account" on public.virtual_accounts;
create policy "Users can view their virtual account"
    on public.virtual_accounts for select
    using (auth.uid() = user_id);

drop policy if exists "Users can view their virtual positions" on public.virtual_positions;
create policy "Users can view their virtual positions"
    on public.virtual_positions for select
    using (auth.uid() = user_id);

drop policy if exists "Users can view their virtual orders" on public.virtual_orders;
create policy "Users can view their virtual orders"
    on public.virtual_orders for select
    using (auth.uid() = user_id);

drop policy if exists "Users can view their broker config" on public.user_broker_configs;
create policy "Users can view their broker config"
    on public.user_broker_configs for select
    using (auth.uid() = user_id);

drop policy if exists "Users can insert their broker config" on public.user_broker_configs;
create policy "Users can insert their broker config"
    on public.user_broker_configs for insert
    with check (auth.uid() = user_id);

drop policy if exists "Users can update their broker config" on public.user_broker_configs;
create policy "Users can update their broker config"
    on public.user_broker_configs for update
    using (auth.uid() = user_id)
    with check (auth.uid() = user_id);

drop policy if exists "Users can delete their broker config" on public.user_broker_configs;
create policy "Users can delete their broker config"
    on public.user_broker_configs for delete
    using (auth.uid() = user_id);

create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
    insert into public.virtual_accounts (user_id, balance)
    values (new.id, 100000.00)
    on conflict (user_id) do nothing;
    return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
    after insert on auth.users
    for each row execute procedure public.handle_new_user();

create or replace function public.execute_virtual_order(
    p_symbol text,
    p_side text,
    p_quantity numeric,
    p_price numeric,
    p_stop_loss numeric default null,
    p_take_profit numeric default null,
    p_exit_price numeric default null
)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
    v_user_id uuid := auth.uid();
    v_side text := lower(trim(p_side));
    v_symbol text := upper(trim(p_symbol));
    v_fill_price numeric(18, 8);
    v_balance numeric(18, 2);
    v_quantity numeric(24, 8);
    v_average_entry numeric(18, 8);
    v_realized_pnl numeric(18, 2) := 0;
    v_position_stop_loss numeric(18, 8);
    v_position_take_profit numeric(18, 8);
    v_order public.virtual_orders%rowtype;
    v_position public.virtual_positions%rowtype;
    v_account public.virtual_accounts%rowtype;
begin
    if v_user_id is null then
        raise exception 'Authentication required';
    end if;
    if v_side not in ('buy', 'sell') then
        raise exception 'side must be buy or sell';
    end if;
    if v_symbol = '' or p_quantity is null or p_quantity <= 0 then
        raise exception 'symbol and positive quantity are required';
    end if;
    if p_price is null or p_price <= 0 or (p_exit_price is not null and p_exit_price <= 0) then
        raise exception 'price and exit_price must be positive';
    end if;

    v_fill_price := case when v_side = 'sell' then coalesce(p_exit_price, p_price) else p_price end;

    select account.balance into v_balance
    from public.virtual_accounts as account
    where account.user_id = v_user_id
    for update;

    if not found then
        raise exception 'Virtual account not found';
    end if;

    select position.* into v_position
    from public.virtual_positions as position
    where position.user_id = v_user_id and position.symbol = v_symbol
    for update;
    v_position_stop_loss := v_position.stop_loss;
    v_position_take_profit := v_position.take_profit;

    if v_side = 'buy' then
        if v_balance < p_quantity * v_fill_price then
            raise exception 'Insufficient virtual balance';
        end if;
        v_quantity := coalesce(v_position.quantity, 0) + p_quantity;
        v_average_entry := case
            when coalesce(v_position.quantity, 0) = 0 then v_fill_price
            else ((v_position.quantity * v_position.average_entry_price) + (p_quantity * v_fill_price)) / v_quantity
        end;

        update public.virtual_accounts as account
        set balance = account.balance - (p_quantity * v_fill_price),
            updated_at = now()
        where account.user_id = v_user_id;

        insert into public.virtual_positions (
            user_id, symbol, quantity, average_entry_price, stop_loss, take_profit, exit_price, updated_at
        )
        values (
            v_user_id, v_symbol, v_quantity, v_average_entry,
            p_stop_loss, p_take_profit, null, now()
        )
        on conflict (user_id, symbol) do update
        set quantity = excluded.quantity,
            average_entry_price = excluded.average_entry_price,
            stop_loss = coalesce(excluded.stop_loss, public.virtual_positions.stop_loss),
            take_profit = coalesce(excluded.take_profit, public.virtual_positions.take_profit),
            exit_price = null,
            updated_at = now()
        returning * into v_position;
    else
        if not found or v_position.quantity < p_quantity then
            raise exception 'Insufficient position quantity to sell';
        end if;

        v_realized_pnl := (v_fill_price - v_position.average_entry_price) * p_quantity;
        v_quantity := v_position.quantity - p_quantity;

        update public.virtual_accounts as account
        set balance = account.balance + (p_quantity * v_fill_price),
            realized_pnl = account.realized_pnl + v_realized_pnl,
            updated_at = now()
        where account.user_id = v_user_id;

        update public.virtual_positions as position
        set quantity = v_quantity,
            exit_price = v_fill_price,
            realized_pnl = position.realized_pnl + v_realized_pnl,
            stop_loss = case when v_quantity = 0 then null else position.stop_loss end,
            take_profit = case when v_quantity = 0 then null else position.take_profit end,
            updated_at = now()
        where position.user_id = v_user_id and position.symbol = v_symbol
        returning * into v_position;
    end if;

    insert into public.virtual_orders (
        user_id, symbol, side, quantity, price, stop_loss, take_profit, exit_price, realized_pnl
    )
    values (
        v_user_id, v_symbol, v_side, p_quantity, v_fill_price,
        case when v_side = 'buy' then p_stop_loss else v_position_stop_loss end,
        case when v_side = 'buy' then p_take_profit else v_position_take_profit end,
        case when v_side = 'sell' then v_fill_price else null end,
        v_realized_pnl
    )
    returning * into v_order;

    select account.* into v_account
    from public.virtual_accounts as account
    where account.user_id = v_user_id;

    return jsonb_build_object(
        'order', to_jsonb(v_order),
        'position', to_jsonb(v_position),
        'account', to_jsonb(v_account),
        'exit_price', case when v_side = 'sell' then v_fill_price else null end,
        'realized_pnl', v_realized_pnl
    );
end;
$$;

revoke all on function public.execute_virtual_order(text, text, numeric, numeric, numeric, numeric, numeric) from public;
grant execute on function public.execute_virtual_order(text, text, numeric, numeric, numeric, numeric, numeric) to authenticated;

create or replace function public.reset_virtual_account()
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
    v_user_id uuid := auth.uid();
    v_account public.virtual_accounts%rowtype;
begin
    if v_user_id is null then
        raise exception 'Authentication required';
    end if;

    update public.virtual_accounts as account
    set balance = 100000.00,
        realized_pnl = 0,
        updated_at = now()
    where account.user_id = v_user_id
    returning * into v_account;
    if not found then
        raise exception 'Virtual account not found';
    end if;

    delete from public.virtual_positions as position where position.user_id = v_user_id;
    delete from public.virtual_orders as orders where orders.user_id = v_user_id;
    return to_jsonb(v_account);
end;
$$;

revoke all on function public.reset_virtual_account() from public;
grant execute on function public.reset_virtual_account() to authenticated;
