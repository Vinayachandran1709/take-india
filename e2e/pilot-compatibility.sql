-- Run exclusively inside pilot-rehearsal.cjs on the fresh, disposable legacy schema.
DO $$
DECLARE
    m uuid := gen_random_uuid();
    c uuid := gen_random_uuid();
    s uuid := gen_random_uuid();
    b uuid := gen_random_uuid();
BEGIN
    IF EXISTS (SELECT 1 FROM merchants) THEN RAISE EXCEPTION 'Expected fresh fixture'; END IF;
    INSERT INTO merchants(id,business_name,slug,business_type,owner_name,phone_number,email,
        password_hash,timezone,is_active,trial_ends_at)
    VALUES(m,'Legacy','legacy-pilot','SALON','Example','+919000000001','legacy@example.com',
        'disabled','Asia/Kolkata',true,'2030-02-01T00:00:00Z');
    INSERT INTO operating_hours(id,merchant_id,day_of_week,is_closed)
        VALUES(gen_random_uuid(),m,6,true);
    INSERT INTO customers(id,merchant_id,full_name,phone_number,total_bookings_count)
        VALUES(c,m,'Guest','+919000000002',1);
    INSERT INTO services(id,merchant_id,title,category,booking_mode,price,advance_token_amount,is_active,duration_minutes)
        VALUES(s,m,'Haircut','Hair','APPOINTMENT',800,100,true,60);
    INSERT INTO bookings(id,booking_reference,merchant_id,service_id,customer_id,booking_date,start_time,end_time,
        custom_field_responses,total_amount,amount_to_pay,amount_paid,payment_status,booking_status,advance_status)
        VALUES(b,'LEGACY-TEST',m,s,c,'2030-01-15','10:00','11:00','{}',700,100,100,'ADVANCE_PAID','CONFIRMED','RECEIVED');
    INSERT INTO booking_management_links(token_hash,booking_id,merchant_id) VALUES(repeat('a',64),b,m);
    INSERT INTO billing_payments(id,merchant_id,razorpay_payment_id,razorpay_subscription_id,amount_paise,currency,status)
        VALUES(gen_random_uuid(),m,'synthetic-payment','synthetic-subscription',149900,'INR','captured');
END $$;
