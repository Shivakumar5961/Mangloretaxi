-- Run this in Supabase Dashboard -> SQL Editor -> New Query

create table if not exists public.bookings (
    ref_id text primary key,
    status text not null default 'Pending',
    customer_name text not null,
    phone text not null,
    email text,
    trip_type text not null,
    pickup text not null,
    drop_location text not null,
    travel_date text not null,
    pickup_time text not null,
    vehicle text not null,
    passengers text not null default '1',
    luggage text,
    rental_duration text,
    additional_requirements text,
    special_instructions text,
    created_at timestamptz not null default now()
);

create table if not exists public.enquiries (
    id text primary key,
    name text not null,
    contact text not null,
    message text not null,
    created_at timestamptz not null default now()
);

-- Keep direct browser access locked down; server.py accesses via SUPABASE_SERVICE_ROLE_KEY
alter table public.bookings enable row level security;
alter table public.enquiries enable row level security;
