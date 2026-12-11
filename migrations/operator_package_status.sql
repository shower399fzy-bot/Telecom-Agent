-- 在已有的模拟运营商库执行一次。历史用量和生效时间未知，新增列保留 NULL。
ALTER TABLE accounts ADD COLUMN package_status JSON NULL;

-- 保存每笔办理成功时的状态，旧确认编号重试时仍返回原办理结果。
ALTER TABLE package_changes ADD COLUMN package_status JSON NULL;
