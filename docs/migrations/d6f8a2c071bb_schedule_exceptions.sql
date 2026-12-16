BEGIN;

-- Running upgrade 7a41f0d62b33 -> d6f8a2c071bb

ALTER TABLE batch_schedules ADD COLUMN one_off_date DATE;

ALTER TABLE batch_schedules ADD COLUMN staff_member_id UUID;

ALTER TABLE batch_schedules ADD CONSTRAINT fk_batch_staff_tenant FOREIGN KEY(staff_member_id, merchant_id) REFERENCES staff_members (id, merchant_id) ON DELETE RESTRICT;

ALTER TABLE batch_schedules DROP CONSTRAINT uq_batch_schedule_identity;

CREATE UNIQUE INDEX uq_batch_schedule_identity ON batch_schedules (service_id, day_of_week, start_time) WHERE one_off_date IS NULL;

CREATE UNIQUE INDEX uq_batch_one_off_identity ON batch_schedules (service_id, one_off_date, start_time) WHERE one_off_date IS NOT NULL AND is_active;

CREATE TABLE schedule_exceptions (
    id UUID NOT NULL,
    merchant_id UUID NOT NULL,
    service_id UUID,
    batch_schedule_id UUID,
    staff_member_id UUID,
    new_staff_member_id UUID,
    replace_teacher BOOLEAN NOT NULL,
    kind VARCHAR(24) NOT NULL,
    booking_date DATE NOT NULL,
    start_time TIME WITHOUT TIME ZONE,
    end_time TIME WITHOUT TIME ZONE,
    max_capacity INTEGER,
    reason VARCHAR(300),
    resources JSONB NOT NULL,
    intervals JSONB NOT NULL,
    is_active BOOLEAN NOT NULL,
    request_id UUID NOT NULL,
    request_hash VARCHAR(64) NOT NULL,
    last_request_id UUID,
    last_request_hash VARCHAR(64),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT pk_schedule_exceptions PRIMARY KEY (id),
    CONSTRAINT fk_schedule_exceptions_merchant_id_merchants FOREIGN KEY(merchant_id) REFERENCES merchants (id) ON DELETE RESTRICT,
    CONSTRAINT fk_exception_batch_tenant FOREIGN KEY(batch_schedule_id, merchant_id) REFERENCES batch_schedules (id, merchant_id) ON DELETE RESTRICT,
    CONSTRAINT fk_exception_service_tenant FOREIGN KEY(service_id, merchant_id) REFERENCES services (id, merchant_id) ON DELETE RESTRICT,
    CONSTRAINT fk_exception_staff_tenant FOREIGN KEY(staff_member_id, merchant_id) REFERENCES staff_members (id, merchant_id) ON DELETE RESTRICT,
    CONSTRAINT fk_exception_new_staff_tenant FOREIGN KEY(new_staff_member_id, merchant_id) REFERENCES staff_members (id, merchant_id) ON DELETE RESTRICT,
    CONSTRAINT uq_exception_request UNIQUE (merchant_id, request_id),
    CONSTRAINT uq_exception_last_request UNIQUE (merchant_id, last_request_id),
    CONSTRAINT ck_schedule_exceptions_exception_kind CHECK (kind IN ('CANCEL_SESSION','CHANGE_SESSION','EXTRA_SESSION','BLOCK_DAY','STAFF_OFF')),
    CONSTRAINT ck_schedule_exceptions_exception_capacity CHECK (max_capacity IS NULL OR max_capacity > 0)
);

CREATE INDEX ix_exception_merchant_date_active ON schedule_exceptions (merchant_id, booking_date, is_active);

UPDATE alembic_version SET version_num='d6f8a2c071bb' WHERE alembic_version.version_num = '7a41f0d62b33';

COMMIT;
