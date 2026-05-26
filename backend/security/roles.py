VALID_ROLES: set[str] = {
    "employee",
    "hr",
    "finance_manager",
    "security_admin",
    "engineering_lead",
    "executive",
    "auditor",
}

VALID_SENSITIVITY: set[str] = {"public", "internal", "confidential", "restricted"}
VALID_SOURCE_TYPES: set[str] = {"pdf", "csv", "json", "markdown", "text"}
