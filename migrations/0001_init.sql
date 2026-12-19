CREATE TABLE IF NOT EXISTS bookings (
    ref_id TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'Pending',
    customer_name TEXT NOT NULL,
    phone TEXT NOT NULL,
    email TEXT DEFAULT '',
    trip_type TEXT NOT NULL,
    pickup TEXT NOT NULL,
    drop_location TEXT NOT NULL,
    travel_date TEXT NOT NULL,
    pickup_time TEXT NOT NULL,
    vehicle TEXT NOT NULL,
    passengers TEXT NOT NULL DEFAULT '1',
    luggage TEXT DEFAULT '',
    rental_duration TEXT DEFAULT '',
    additional_requirements TEXT DEFAULT '',
    special_instructions TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_bookings_created_at ON bookings (created_at DESC);

CREATE TABLE IF NOT EXISTS enquiries (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    contact TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_enquiries_created_at ON enquiries (created_at DESC);
