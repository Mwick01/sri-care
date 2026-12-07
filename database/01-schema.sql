CREATE DATABASE IF NOT EXISTS customer_db CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE DATABASE IF NOT EXISTS billing_db CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE DATABASE IF NOT EXISTS notification_db CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;

USE customer_db;
CREATE TABLE customers (
  customer_id INT AUTO_INCREMENT PRIMARY KEY,
  full_name VARCHAR(150) NOT NULL,
  mobile_number VARCHAR(15) NOT NULL UNIQUE,
  email VARCHAR(150),
  status ENUM('ACTIVE','SUSPENDED') NOT NULL DEFAULT 'ACTIVE',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE accounts (
  account_id INT AUTO_INCREMENT PRIMARY KEY,
  customer_id INT NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  token_version INT NOT NULL DEFAULT 0,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);
CREATE TABLE otp_codes (
  otp_id INT AUTO_INCREMENT PRIMARY KEY,
  customer_id INT NOT NULL,
  otp_hash VARCHAR(255) NOT NULL,
  purpose ENUM('REGISTRATION','PASSWORD_RESET') NOT NULL,
  expires_at DATETIME NOT NULL,
  attempts INT NOT NULL DEFAULT 0,
  used BOOLEAN NOT NULL DEFAULT FALSE,
  verification_token_hash VARCHAR(255),
  verified_at DATETIME,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_otp_lookup (customer_id, purpose, created_at),
  FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);
CREATE TABLE services (
  service_id INT AUTO_INCREMENT PRIMARY KEY,
  service_code VARCHAR(50) NOT NULL UNIQUE,
  name VARCHAR(100) NOT NULL,
  description TEXT NOT NULL,
  category ENUM('VOICE','DATA','VAS') NOT NULL,
  service_type ENUM('SUBSCRIPTION','TOPUP') NOT NULL,
  price DECIMAL(10,2) NOT NULL CHECK (price >= 0),
  available BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE subscriptions (
  subscription_id INT AUTO_INCREMENT PRIMARY KEY,
  customer_id INT NOT NULL,
  service_id INT NOT NULL,
  request_id VARCHAR(100) NOT NULL UNIQUE,
  status ENUM('PENDING','ACTIVE','INACTIVE','FAILED','UNKNOWN') NOT NULL DEFAULT 'PENDING',
  provisioning_ref VARCHAR(100),
  activated_at DATETIME,
  deactivated_at DATETIME,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_subscription_customer (customer_id, service_id, status),
  FOREIGN KEY (customer_id) REFERENCES customers(customer_id),
  FOREIGN KEY (service_id) REFERENCES services(service_id)
);

USE billing_db;
CREATE TABLE bills (
  bill_id INT AUTO_INCREMENT PRIMARY KEY,
  customer_id INT NOT NULL,
  billing_period CHAR(7) NOT NULL,
  amount DECIMAL(10,2) NOT NULL CHECK (amount > 0),
  generated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  due_date DATE NOT NULL,
  status ENUM('UNPAID','PAID','OVERDUE') NOT NULL DEFAULT 'UNPAID',
  paid_at DATETIME,
  UNIQUE KEY uq_customer_period (customer_id, billing_period),
  INDEX idx_bill_status_due (status, due_date)
);
CREATE TABLE payments (
  payment_id INT AUTO_INCREMENT PRIMARY KEY,
  bill_id INT NOT NULL,
  transaction_ref VARCHAR(100) NOT NULL UNIQUE,
  gateway_ref VARCHAR(100) UNIQUE,
  amount DECIMAL(10,2) NOT NULL CHECK (amount > 0),
  status ENUM('PENDING','SUCCESS','FAILED','CANCELLED') NOT NULL DEFAULT 'PENDING',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  completed_at DATETIME,
  active_bill_id INT GENERATED ALWAYS AS (CASE WHEN status IN ('PENDING','SUCCESS') THEN bill_id ELSE NULL END) STORED,
  UNIQUE KEY uq_active_bill (active_bill_id),
  FOREIGN KEY (bill_id) REFERENCES bills(bill_id)
);
CREATE TABLE reminder_logs (
  reminder_id INT AUTO_INCREMENT PRIMARY KEY,
  bill_id INT NOT NULL,
  reminder_type VARCHAR(50) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_bill_reminder (bill_id, reminder_type),
  FOREIGN KEY (bill_id) REFERENCES bills(bill_id)
);

USE notification_db;
CREATE TABLE notifications (
  notification_id INT AUTO_INCREMENT PRIMARY KEY,
  event_id CHAR(36) NOT NULL,
  customer_id INT NOT NULL,
  event_type VARCHAR(50) NOT NULL,
  channel ENUM('EMAIL','SMS','PUSH') NOT NULL,
  recipient VARCHAR(255),
  message TEXT NOT NULL,
  status ENUM('PENDING','SENT','FAILED','SKIPPED') NOT NULL DEFAULT 'PENDING',
  attempts INT NOT NULL DEFAULT 0,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  sent_at DATETIME,
  UNIQUE KEY uq_event_channel (event_id, channel),
  INDEX idx_notification_customer (customer_id, created_at)
);
