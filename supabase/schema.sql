-- Pet Boarding Intake Agent — Supabase schema
-- Run this in the Supabase SQL editor before anything else.

create extension if not exists "pgcrypto";

create table owners (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  email text,
  phone text,
  emergency_contact text,
  created_at timestamptz default now()
);

create table pets (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid references owners(id) on delete cascade,
  name text not null,
  species text not null,          -- 'dog' | 'cat'
  breed text,
  size_category text,             -- 'small' | 'medium' | 'large'  (dogs only; null for cats)
  temperament_notes text,
  medical_notes text,             -- e.g. medication schedule, allergies, chronic conditions
  created_at timestamptz default now()
);

create table vaccinations (
  id uuid primary key default gen_random_uuid(),
  pet_id uuid references pets(id) on delete cascade,
  vaccine_type text not null,     -- 'rabies' | 'bordetella' | 'dhpp' | 'fvrcp'
  expiration_date date not null,
  verified boolean default false,
  created_at timestamptz default now()
);

create table bookings (
  id uuid primary key default gen_random_uuid(),
  pet_id uuid references pets(id) on delete cascade,
  start_date date not null,
  end_date date not null,
  status text default 'pending',  -- 'pending' | 'confirmed' | 'waitlisted' | 'cancelled'
  run_type text,                  -- e.g. 'small_dog_area', 'large_dog_area', 'cat_suite'
  created_at timestamptz default now()
);

create table care_sheets (
  id uuid primary key default gen_random_uuid(),
  booking_id uuid references bookings(id) on delete cascade,
  medication_schedule jsonb,
  dietary_notes text,
  behavioral_notes text,
  generated_at timestamptz default now()
);

-- Facility capacity per run type — simple fixed-slot model, enough for a weekend build.
-- A booking occupies one slot in its run_type for every day of the stay; capacity
-- checks compare requested dates against total_slots per run_type.
create table facility_runs (
  run_type text primary key,      -- 'small_dog_area' | 'large_dog_area' | 'cat_suite'
  total_slots integer not null
);

insert into facility_runs (run_type, total_slots) values
  ('small_dog_area', 6),
  ('large_dog_area', 4),
  ('cat_suite', 8);

-- Indexes for the lookups the agent's tools will run most often
create index idx_pets_owner on pets(owner_id);
create index idx_vaccinations_pet on vaccinations(pet_id);
create index idx_bookings_pet on bookings(pet_id);
create index idx_bookings_dates on bookings(start_date, end_date);