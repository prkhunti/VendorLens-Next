# Consequential-action connectors

The existing supplier adapter is an in-memory boundary. No real Jira, Slack,
ServiceNow or email integration is supplied here.

Proposals should define narrow typed actions, minimum scopes, idempotency behavior,
timeouts, receipts, failure recovery and a synthetic sandbox. Execution must reload
immutable approved arguments by action ID and enforce independent approval. Models
must not supply replacement write arguments. Notifications and exports can contain
sensitive supplier data and need an explicit authorization boundary.
