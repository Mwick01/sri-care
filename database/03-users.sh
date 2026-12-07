#!/usr/bin/env bash
set -euo pipefail
# Constrain demo passwords so interpolating SQL string literals is safe.
for name in CUSTOMER_DB_PASSWORD BILLING_DB_PASSWORD NOTIFICATION_DB_PASSWORD; do
  if [[ ! "${!name}" =~ ^[A-Za-z0-9_@%+.-]{12,128}$ ]]; then
    echo "Invalid $name: use 12-128 characters from A-Z a-z 0-9 _ @ % + . -" >&2
    exit 1
  fi
done
MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql --protocol=socket -uroot <<SQL
CREATE USER 'customer_app'@'%' IDENTIFIED BY '${CUSTOMER_DB_PASSWORD}';
CREATE USER 'billing_app'@'%' IDENTIFIED BY '${BILLING_DB_PASSWORD}';
CREATE USER 'notification_app'@'%' IDENTIFIED BY '${NOTIFICATION_DB_PASSWORD}';
GRANT SELECT, INSERT, UPDATE, DELETE ON customer_db.* TO 'customer_app'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON billing_db.* TO 'billing_app'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON notification_db.* TO 'notification_app'@'%';
SQL
