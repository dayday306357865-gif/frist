-- PostgreSQL 15+
-- MVP schema for 标约智枢

create extension if not exists "uuid-ossp";
create extension if not exists vector;

create table if not exists bids (
  id uuid primary key default uuid_generate_v4(),
  project_name text not null,
  customer_name text not null,
  tender_file_url text not null,
  status text not null default 'uploaded',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists bid_extractions (
  id uuid primary key default uuid_generate_v4(),
  bid_id uuid not null references bids(id) on delete cascade,
  extracted_json jsonb not null,
  parser_version text not null,
  created_at timestamptz not null default now()
);

create table if not exists company_parameters (
  id uuid primary key default uuid_generate_v4(),
  domain text not null,
  param_key text not null,
  param_value text not null,
  source text,
  updated_at timestamptz not null default now()
);

create index if not exists idx_company_parameters_domain on company_parameters(domain);

create table if not exists contract_templates (
  id uuid primary key default uuid_generate_v4(),
  template_code text not null unique,
  template_name text not null,
  file_url text not null,
  version int not null default 1,
  is_active boolean not null default true,
  created_at timestamptz not null default now()
);

create table if not exists contracts (
  id uuid primary key default uuid_generate_v4(),
  bid_id uuid not null references bids(id) on delete cascade,
  template_id uuid references contract_templates(id),
  version int not null default 1,
  contract_file_url text,
  content_text text,
  status text not null default 'draft_ready',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists audit_reports (
  id uuid primary key default uuid_generate_v4(),
  contract_id uuid not null references contracts(id) on delete cascade,
  risk_score int not null,
  risk_level text not null,
  findings_json jsonb not null,
  compliance_status text not null,
  created_at timestamptz not null default now()
);

create table if not exists knowledge_chunks (
  id uuid primary key default uuid_generate_v4(),
  source_type text not null, -- tender/history_contract/law_rule
  source_id text not null,
  chunk_text text not null,
  embedding vector(1536),
  metadata jsonb default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create index if not exists idx_knowledge_chunks_source on knowledge_chunks(source_type, source_id);

create table if not exists agent_runs (
  id uuid primary key default uuid_generate_v4(),
  task_type text not null, -- bid_analyze/contract_generate/contract_audit
  biz_id uuid not null,
  agent_name text not null,
  input_json jsonb not null,
  output_json jsonb,
  model_name text,
  status text not null default 'running',
  created_at timestamptz not null default now(),
  finished_at timestamptz
);

create table if not exists audit_trails (
  id uuid primary key default uuid_generate_v4(),
  biz_type text not null, -- bid/contract/report
  biz_id uuid not null,
  action text not null,
  actor text not null,
  detail_json jsonb default '{}'::jsonb,
  created_at timestamptz not null default now()
);
