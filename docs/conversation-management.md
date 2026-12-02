# Conversation Management

- **Tables**: `conversations`, `conversation_messages`, `assistant_runs`, `assistant_events` (migration `0008_phase13_assistant_monitoring`).
- **Ownership**: Conversations are scoped to `(workspace_id, user_id)`. Private conversations cannot be read, modified, streamed, or deleted by other workspace users (except workspace `admin`).
- **Idempotency**: `idempotency_key` on `POST .../messages` prevents duplicate turns and duplicate investigations on retry.
- **Lifecycle**: `ACTIVE`, `ARCHIVED`, and hard deletion with audit logging (`assistant.conversation.created`, `assistant.conversation.deleted`, `assistant.message.processed`).
