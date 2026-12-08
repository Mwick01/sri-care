-- Fictional demo records only. Never send messages to these numbers.
USE customer_db;
INSERT INTO customers (customer_id, full_name, mobile_number, email, status) VALUES
(1, 'Demo Customer One', '0770000001', 'customer1@example.test', 'ACTIVE'),
(2, 'Demo Customer Two', '0770000002', 'customer2@example.test', 'ACTIVE'),
(3, 'Suspended Demo Customer', '0770000003', 'customer3@example.test', 'SUSPENDED');
INSERT INTO services (service_code, name, description, category, service_type, price) VALUES
('ROAMING', 'International Roaming', 'Enable international roaming.', 'VOICE', 'SUBSCRIPTION', 0.00),
('RINGTONE', 'Ring-in Tone', 'Personalize the caller ring-in tone.', 'VAS', 'SUBSCRIPTION', 100.00),
('VOICE_500', '500 Minute Package', 'Activate a voice package.', 'VOICE', 'SUBSCRIPTION', 350.00),
('DATA_5GB', '5 GB Data Top-up', 'One-time data allocation.', 'DATA', 'TOPUP', 500.00);

USE billing_db;
INSERT INTO bills (customer_id, billing_period, amount, generated_at, due_date, status, paid_at) VALUES
(1, DATE_FORMAT(CURRENT_DATE - INTERVAL 3 MONTH, '%Y-%m'), 1500.00, CURRENT_TIMESTAMP - INTERVAL 75 DAY, CURRENT_DATE - INTERVAL 60 DAY, 'PAID', CURRENT_TIMESTAMP - INTERVAL 65 DAY),
(1, DATE_FORMAT(CURRENT_DATE - INTERVAL 2 MONTH, '%Y-%m'), 2200.00, CURRENT_TIMESTAMP - INTERVAL 45 DAY, CURRENT_DATE - INTERVAL 30 DAY, 'PAID', CURRENT_TIMESTAMP - INTERVAL 35 DAY),
(1, DATE_FORMAT(CURRENT_DATE - INTERVAL 1 MONTH, '%Y-%m'), 1850.00, CURRENT_TIMESTAMP, CURRENT_DATE + INTERVAL 8 DAY, 'UNPAID', NULL),
(2, DATE_FORMAT(CURRENT_DATE - INTERVAL 1 MONTH, '%Y-%m'), 950.00, CURRENT_TIMESTAMP - INTERVAL 15 DAY, CURRENT_DATE - INTERVAL 2 DAY, 'OVERDUE', NULL);
