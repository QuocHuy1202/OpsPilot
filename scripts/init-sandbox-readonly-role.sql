-- Dedicated least-privilege read-only role for OpsPilot Phase 3 DB investigation tools.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sandbox_readonly') THEN
        CREATE ROLE sandbox_readonly WITH LOGIN PASSWORD 'CHANGE_ME_SANDBOX_RO_PASSWORD' NOSUPERUSER NOCREATEDB NOCREATEROLE;
    END IF;
END
$$;

ALTER ROLE sandbox_readonly SET default_transaction_read_only = on;
ALTER ROLE sandbox_readonly SET statement_timeout = '5000';

REVOKE ALL ON DATABASE orders_sandbox FROM sandbox_readonly;
GRANT CONNECT ON DATABASE orders_sandbox TO sandbox_readonly;
GRANT USAGE ON SCHEMA public TO sandbox_readonly;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM sandbox_readonly;
GRANT SELECT ON TABLE customers, products, orders, order_items TO sandbox_readonly;
