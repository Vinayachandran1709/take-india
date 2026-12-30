-- Partner links: read only. Paste it into the Neon SQL Editor. It shows no customer data.
SELECT m.referral_code AS code,
       count(*) AS sign_ups,
       count(*) FILTER (WHERE m.onboarding_status = 'complete') AS setups_finished,
       count(*) FILTER (WHERE EXISTS (
           SELECT 1 FROM bookings b WHERE b.merchant_id = m.id)) AS with_first_booking,
       count(*) FILTER (WHERE p.paid > 0) AS paying_businesses,
       round(coalesce(sum(p.paid), 0) / 100.0, 2) AS amount_paid_rs,
       count(m.referral_note) AS check_own_sign_up,
       coalesce(sum(d.waiting), 0) AS reports_waiting,
       coalesce(sum(d.failed), 0) AS reports_failed
FROM merchants m
LEFT JOIN LATERAL (
    SELECT sum(amount_paise) AS paid FROM billing_payments
    WHERE merchant_id = m.id AND status = 'captured') p ON true
LEFT JOIN LATERAL (
    SELECT count(*) FILTER (WHERE status = 'queued') AS waiting,
           count(*) FILTER (WHERE status = 'failed') AS failed
    FROM affiliate_deliveries WHERE merchant_id = m.id) d ON true
WHERE m.referral_code IS NOT NULL AND NOT m.is_demo_store
GROUP BY m.referral_code
ORDER BY paying_businesses DESC, sign_ups DESC, code
