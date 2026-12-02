# Intent Routing & Reasoning Provenance

`backend/app/assistant/intent_router.py` classifies user turns into 19 typed intents (`GENERAL_CONVERSATION`, `SYSTEM_HEALTH_CHECK`, `SERVICE_HEALTH_CHECK`, `METRICS_QUERY`, `LOG_ANALYSIS`, `DATABASE_ANALYSIS`, `TRACE_ANALYSIS`, `DEPLOYMENT_REVIEW`, `INCIDENT_INVESTIGATION`, `INVESTIGATION_FOLLOWUP`, `REMEDIATION_RECOMMENDATION`, `APPROVAL_STATUS`, `RECOVERY_VERIFICATION`, `MEMORY_SEARCH`, `REPORT_GENERATION`, `MONITORING_CONFIGURATION`, `SCHEDULED_TASK_CONFIGURATION`, `CLARIFICATION_REQUIRED`, `UNSUPPORTED_REQUEST`).

- Keyword/rule routing always records `intent_provenance = "DETERMINISTIC_ROUTER"` and is never misrepresented as semantic LLM reasoning.
- Destructive requests (`drop table`, `rm -rf`, `delete production`) route to `UNSUPPORTED_REQUEST`.
- Ambiguous investigation requests without a resolvable service route to `CLARIFICATION_REQUIRED`.
