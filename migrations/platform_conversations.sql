-- 在已有平台库中执行一次。迁移期间暂停工单和消息写入。
CREATE TABLE IF NOT EXISTS conversations (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    created_at DATETIME NOT NULL
) ENGINE=InnoDB;

ALTER TABLE tickets ADD COLUMN conversation_id INT NULL;
ALTER TABLE messages ADD COLUMN conversation_id INT NULL, MODIFY ticket_id INT NULL;

-- 历史工单各自拥有一段会话，其历史消息归入同一会话。
INSERT INTO conversations (id, created_at) SELECT id, created_at FROM tickets;
UPDATE tickets SET conversation_id = id;
UPDATE messages m JOIN tickets t ON m.ticket_id = t.id SET m.conversation_id = t.conversation_id;

ALTER TABLE tickets MODIFY conversation_id INT NOT NULL,
    ADD INDEX ix_tickets_conversation_id (conversation_id),
    ADD FOREIGN KEY (conversation_id) REFERENCES conversations(id);
ALTER TABLE messages MODIFY conversation_id INT NOT NULL,
    ADD INDEX ix_messages_conversation_id (conversation_id),
    ADD FOREIGN KEY (conversation_id) REFERENCES conversations(id);
