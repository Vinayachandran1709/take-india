-- Partner commission by creator code and month. Read only. Paste it into the Neon SQL Editor.
-- Rs 1,000 for each of the first 6 captured subscription payments of a business, at most Rs 6,000.
-- Refunded payments do not count. A new subscription of the same business continues the count.
-- Months follow the payment date in India.
WITH payments AS (
    SELECT m.id AS merchant_id, m.referral_code AS code, m.referral_note, p.status,
           coalesce(p.paid_at, p.created_at) AS paid,
           row_number() OVER (
               PARTITION BY m.id, p.status
               ORDER BY coalesce(p.paid_at, p.created_at), p.created_at, p.id) AS number
    FROM billing_payments p
    JOIN merchants m ON m.id = p.merchant_id
    WHERE m.referral_code IS NOT NULL AND NOT m.is_demo_store
      AND p.status IN ('captured', 'refunded'))
SELECT code,
       to_char(paid AT TIME ZONE 'Asia/Kolkata', 'YYYY-MM') AS month,
       count(DISTINCT merchant_id) FILTER (
           WHERE status = 'captured' AND number <= 6) AS businesses,
       count(*) FILTER (WHERE status = 'captured' AND number <= 6) AS payments_that_earn,
       1000 * count(*) FILTER (WHERE status = 'captured' AND number <= 6) AS commission_rs,
       count(*) FILTER (WHERE status = 'captured' AND number > 6) AS payments_after_6,
       count(*) FILTER (WHERE status = 'refunded') AS refunded_payments,
       count(DISTINCT merchant_id) FILTER (
           WHERE referral_note IS NOT NULL) AS check_own_sign_up
FROM payments
GROUP BY code, month
ORDER BY month, code
