-- Namma Oota books. Money is integer paise.

create table if not exists book_meta (
  id integer primary key default 1,
  opening_balance bigint not null,
  closing_balance bigint not null,
  closing_date date,
  text_dates integer not null default 0,
  blank_shortfall integer not null default 0,
  fixes jsonb not null default '[]'::jsonb
);

create table if not exists outlets (
  code text primary key,
  name text not null,
  swiggy_id text,
  zomato_id text
);

create table if not exists daily_sales (
  id bigserial primary key,
  sale_date date not null,
  month integer not null,
  outlet text not null,
  channel text not null,
  orders integer not null,
  gross bigint not null,
  discount bigint not null,
  loyalty bigint not null,
  net bigint not null,
  gst bigint not null,
  billed bigint not null,
  cash bigint not null,
  upi bigint not null,
  card bigint not null,
  collected bigint not null,
  commission bigint not null,
  gst_comm bigint not null,
  penalty bigint not null
);

create table if not exists vendors (
  id text primary key,
  name text not null,
  category text,
  status text,
  credit_days integer
);

create table if not exists purchase_invoices (
  invoice text primary key,
  invoice_date date,
  vendor_id text,
  bill_name text,
  vendor text,
  bill_to text,
  category text,
  description text,
  total bigint not null,
  due date,
  paid bigint not null,
  balance bigint not null,
  status text
);

create table if not exists aggregator_payouts (
  id text primary key,
  aggregator text not null,
  restaurant_id text,
  outlet text,
  period_from date,
  period_to date,
  orders integer,
  net_value bigint,
  commission bigint,
  gst_comm bigint,
  penalty bigint,
  ads bigint,
  tds bigint,
  expected bigint,
  payout_date date,
  received bigint,
  utr text,
  difference bigint,
  status text,
  remarks text
);

create table if not exists catering_invoices (
  invoice text primary key,
  invoice_date date,
  client text,
  outlet text,
  total bigint,
  due date,
  received bigint,
  balance bigint,
  status text
);

create table if not exists petty_cash (
  id bigserial primary key,
  entry_date date,
  month integer,
  outlet text,
  item text,
  paid_to text,
  amount bigint,
  bill text,
  cashier text
);

create table if not exists cash_upi_variance (
  id bigserial primary key,
  entry_date date,
  month integer,
  outlet text,
  cashier text,
  cash_pos bigint,
  upi_pos bigint,
  cash_counted bigint,
  upi_report bigint,
  cash_diff bigint,
  upi_diff bigint,
  net_diff bigint,
  remarks text
);

create table if not exists bank_statement (
  id bigserial primary key,
  txn_date date,
  narration text,
  ref text,
  dr bigint,
  cr bigint,
  balance bigint,
  category text,
  outlet text,
  utr text
);

create index if not exists daily_sales_month_idx on daily_sales (month, outlet, channel);
create index if not exists payouts_date_idx on aggregator_payouts (aggregator, payout_date);
create index if not exists purchases_vendor_idx on purchase_invoices (vendor_id);
