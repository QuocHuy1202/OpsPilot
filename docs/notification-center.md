# Persistent In-App Notification Center

- **Table**: `notifications` (`category`, `severity`, `title`, `message`, `resource_type`, `resource_id`, `deep_link`, `dedup_key`, `read_at`).
- **Deduplication**: Unread notifications sharing the same `(workspace_id, dedup_key)` update in place instead of flooding the operator.
- **Frontend**: `Layout.tsx` displays a Notification Bell with live unread count and quick navigation links.
