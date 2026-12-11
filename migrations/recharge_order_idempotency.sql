-- 一次性迁移：先暂停服务，在运营商数据库执行。
ALTER TABLE recharge_orders ADD COLUMN idempotency_key VARCHAR(100)
    CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL;
UPDATE recharge_orders AS o
LEFT JOIN operations AS p ON p.operation_id = o.order_id AND p.operation_type = 'recharge'
SET o.idempotency_key = COALESCE(p.idempotency_key, CONCAT('legacy-', UUID()))
WHERE o.idempotency_key IS NULL;
ALTER TABLE recharge_orders MODIFY idempotency_key VARCHAR(100)
    CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL,
    ADD UNIQUE KEY uq_recharge_orders_idempotency_key (idempotency_key);
