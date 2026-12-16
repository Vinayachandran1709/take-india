BEGIN;

-- Running upgrade c82a6d91e5f0 -> f02a8b6d4c11

ALTER TABLE merchants ADD COLUMN change_cutoff_hours INTEGER;

ALTER TABLE merchants ADD CONSTRAINT ck_merchants_merchant_change_cutoff_nonnegative CHECK (change_cutoff_hours IS NULL OR change_cutoff_hours >= 0);

UPDATE merchants AS m SET change_cutoff_hours = p.cutoff
        FROM (
          SELECT merchant_id, min(cancel_cutoff_hours) AS cutoff
          FROM services
          GROUP BY merchant_id
          HAVING bool_and(allow_cancellations AND reschedule_cutoff_hours IS NOT NULL
                         AND reschedule_cutoff_hours = cancel_cutoff_hours)
             AND min(cancel_cutoff_hours) = max(cancel_cutoff_hours)
        ) AS p WHERE m.id = p.merchant_id;

UPDATE merchants AS m SET change_cutoff_hours = 24
        WHERE NOT EXISTS (SELECT 1 FROM services s WHERE s.merchant_id = m.id);

ALTER TABLE merchants ALTER COLUMN change_cutoff_hours SET DEFAULT '24';

ALTER TABLE bookings ADD COLUMN refund_due BOOLEAN DEFAULT false NOT NULL;

ALTER TABLE bookings ADD COLUMN advance_status VARCHAR(16) DEFAULT 'PAY_AT_VENUE' NOT NULL;

ALTER TABLE bookings ADD CONSTRAINT ck_bookings_booking_advance_status CHECK (advance_status IN ('PAY_AT_VENUE','AWAITING','CLAIMED','RECEIVED','NOT_RECEIVED'));

UPDATE bookings SET advance_status = 'RECEIVED'
        WHERE amount_to_pay > 0 AND amount_paid > 0
          AND payment_status IN ('ADVANCE_PAID', 'FULLY_PAID');

CREATE TABLE booking_management_links (
    token_hash VARCHAR(64) NOT NULL, 
    booking_id UUID NOT NULL, 
    merchant_id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_booking_management_links PRIMARY KEY (token_hash), 
    CONSTRAINT fk_management_link_booking_tenant FOREIGN KEY(booking_id, merchant_id) REFERENCES bookings (id, merchant_id) ON DELETE CASCADE
);

UPDATE alembic_version SET version_num='f02a8b6d4c11' WHERE alembic_version.version_num = 'c82a6d91e5f0';

COMMIT;

