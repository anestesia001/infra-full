CREATE TABLE IF NOT EXISTS equipment (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    category VARCHAR(100) NOT NULL,
    serial_number VARCHAR(100) UNIQUE NOT NULL,
    location VARCHAR(255) NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'available',
    description TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT valid_status CHECK (
        status IN (
            'available',
            'in_use',
            'maintenance',
            'retired'
        )
    )
);

CREATE INDEX IF NOT EXISTS idx_equipment_status
    ON equipment(status);

CREATE INDEX IF NOT EXISTS idx_equipment_category
    ON equipment(category);