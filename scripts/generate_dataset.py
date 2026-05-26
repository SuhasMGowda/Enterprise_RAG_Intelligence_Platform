from pathlib import Path
import csv
import json

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas


ROOT = Path(__file__).resolve().parents[1]
DATASETS = ROOT / "datasets"


PDF_TEXT: dict[str, str] = {
    "hr/hr_leave_policy.pdf": """Contoso HR Leave Policy 2026

Employees receive 18 paid leave days per calendar year. Leave requests must be submitted at least five business days before the first day away.

Sick leave can be requested retroactively within two business days when an employee is unable to file in advance. Managers may approve emergency leave for family care events.

This policy is internal and visible to employees, HR, executives, and auditors.""",
    "security/auth_failure_runbook.pdf": """Security Procedure: Authentication Failure Investigation

Security analysts must correlate authentication failures with access events, API gateway logs, and recent deployments before declaring an incident.

Repeated invalid password attempts from a single IP address over five minutes should be treated as suspicious activity. Failed service-token validation after a deployment requires engineering review.

Only security administrators, engineering leads, executives, and auditors may access this procedure.""",
    "compliance/q1_compliance_report.pdf": """Q1 Compliance Incident Review

Compliance incidents increased from two in February to five in March. Three March incidents were related to delayed access revocation after contractor offboarding.

The March 17 platform deployment changed identity cache invalidation behavior. The compliance team recommended post-deployment access review for privileged systems.

This report supports cross-source reasoning with deployment and security event records.""",
}


TEXT_DOCS: dict[str, str] = {
    "engineering/deployment_notes.md": """# March 17 Identity Platform Deployment

Deployment ID DEP-2026-03-17 replaced the identity cache invalidation worker and adjusted service-token validation.

Post-deployment monitoring showed a temporary increase in authentication failures for expired service tokens between 09:10 and 10:05 UTC. Engineering marked the condition resolved after rolling cache keys.
""",
    "operations/service_metrics.md": """# Operations Metrics Summary

API availability stayed above 99.91 percent during March. The identity service had elevated p95 latency for 42 minutes after deployment DEP-2026-03-17.

Operations recommended correlating customer-facing errors with authentication logs when investigating March access incidents.
""",
}


CSV_ROWS: dict[str, tuple[list[str], list[list[str]]]] = {
    "finance/salary_bands.csv": (
        ["department", "role_family", "median_salary_usd", "growth_yoy_percent"],
        [
            ["engineering", "backend", "166000", "6.8"],
            ["security", "incident_response", "158000", "7.4"],
            ["operations", "site_reliability", "149000", "5.2"],
            ["hr", "people_operations", "118000", "4.1"],
        ],
    ),
    "finance/revenue_summary.csv": (
        ["quarter", "revenue_usd_millions", "gross_margin_percent", "notes"],
        [
            ["2026-Q1", "48.2", "72.4", "Expansion renewals offset identity incident support costs"],
            ["2026-Q2", "51.7", "73.1", "Pipeline improved after compliance remediation package"],
        ],
    ),
}


JSON_DOCS: dict[str, object] = {
    "logs/auth_events.json": [
        {
            "timestamp": "2026-03-17T09:16:04Z",
            "event": "auth.failure",
            "service": "identity-api",
            "reason": "expired_service_token",
            "source_ip": "10.42.8.19",
            "deployment_id": "DEP-2026-03-17",
        },
        {
            "timestamp": "2026-03-17T09:18:31Z",
            "event": "auth.failure",
            "service": "identity-api",
            "reason": "cache_key_miss",
            "source_ip": "10.42.8.19",
            "deployment_id": "DEP-2026-03-17",
        },
        {
            "timestamp": "2026-03-17T10:07:45Z",
            "event": "auth.success",
            "service": "identity-api",
            "reason": "cache_keys_rotated",
            "source_ip": "10.42.8.19",
            "deployment_id": "DEP-2026-03-17",
        },
    ],
    "audit/access_events.json": [
        {
            "timestamp": "2026-03-22T14:03:12Z",
            "actor": "contractor-184",
            "event": "access.revocation.delayed",
            "system": "analytics-warehouse",
            "delay_hours": 31,
            "severity": "high",
        },
        {
            "timestamp": "2026-03-24T16:42:08Z",
            "actor": "contractor-191",
            "event": "access.revocation.delayed",
            "system": "support-console",
            "delay_hours": 18,
            "severity": "medium",
        },
    ],
}


METADATA = {
    "sources": [
        {
            "source_id": "hr_leave_policy",
            "title": "HR Leave Policy 2026",
            "path": "hr/hr_leave_policy.pdf",
            "department": "hr",
            "sensitivity": "internal",
            "allowed_roles": ["employee", "hr", "executive", "auditor"],
            "source_type": "pdf",
            "scenario": "policy lookup",
        },
        {
            "source_id": "security_auth_runbook",
            "title": "Authentication Failure Investigation Runbook",
            "path": "security/auth_failure_runbook.pdf",
            "department": "security",
            "sensitivity": "restricted",
            "allowed_roles": ["security_admin", "engineering_lead", "executive", "auditor"],
            "source_type": "pdf",
            "scenario": "security incident analysis",
        },
        {
            "source_id": "compliance_q1_report",
            "title": "Q1 Compliance Incident Review",
            "path": "compliance/q1_compliance_report.pdf",
            "department": "compliance",
            "sensitivity": "confidential",
            "allowed_roles": ["executive", "auditor"],
            "source_type": "pdf",
            "scenario": "cross-source reasoning",
        },
        {
            "source_id": "engineering_deploy_notes",
            "title": "March 17 Identity Platform Deployment",
            "path": "engineering/deployment_notes.md",
            "department": "engineering",
            "sensitivity": "confidential",
            "allowed_roles": ["engineering_lead", "security_admin", "executive", "auditor"],
            "source_type": "markdown",
            "scenario": "cross-source reasoning",
        },
        {
            "source_id": "operations_service_metrics",
            "title": "Operations Metrics Summary",
            "path": "operations/service_metrics.md",
            "department": "operations",
            "sensitivity": "internal",
            "allowed_roles": ["employee", "engineering_lead", "security_admin", "executive", "auditor"],
            "source_type": "markdown",
            "scenario": "cross-source reasoning",
        },
        {
            "source_id": "finance_salary_bands",
            "title": "Salary Bands and Growth",
            "path": "finance/salary_bands.csv",
            "department": "finance",
            "sensitivity": "restricted",
            "allowed_roles": ["finance_manager", "executive", "auditor"],
            "source_type": "csv",
            "scenario": "salary restriction",
        },
        {
            "source_id": "finance_revenue_summary",
            "title": "Revenue Summary",
            "path": "finance/revenue_summary.csv",
            "department": "finance",
            "sensitivity": "confidential",
            "allowed_roles": ["finance_manager", "executive", "auditor"],
            "source_type": "csv",
            "scenario": "finance trend analysis",
        },
        {
            "source_id": "logs_auth_events",
            "title": "Identity API Authentication Events",
            "path": "logs/auth_events.json",
            "department": "security",
            "sensitivity": "restricted",
            "allowed_roles": ["security_admin", "engineering_lead", "executive", "auditor"],
            "source_type": "json",
            "scenario": "security incident analysis",
        },
        {
            "source_id": "audit_access_events",
            "title": "Privileged Access Audit Events",
            "path": "audit/access_events.json",
            "department": "audit",
            "sensitivity": "confidential",
            "allowed_roles": ["auditor", "security_admin", "executive"],
            "source_type": "json",
            "scenario": "denied access and compliance reasoning",
        },
    ]
}


USER_ROLES = {
    "users": [
        {"username": "alice", "role": "employee", "department": "operations"},
        {"username": "hannah", "role": "hr", "department": "hr"},
        {"username": "frank", "role": "finance_manager", "department": "finance"},
        {"username": "sam", "role": "security_admin", "department": "security"},
        {"username": "erin", "role": "engineering_lead", "department": "engineering"},
        {"username": "eva", "role": "executive", "department": "executive"},
        {"username": "adam", "role": "auditor", "department": "audit"},
    ]
}


def main() -> None:
    for folder in [
        "hr",
        "finance",
        "engineering",
        "security",
        "compliance",
        "operations",
        "logs",
        "policies",
        "audit",
        "metadata",
    ]:
        (DATASETS / folder).mkdir(parents=True, exist_ok=True)

    for relative_path, text in PDF_TEXT.items():
        write_pdf(DATASETS / relative_path, text)
    for relative_path, text in TEXT_DOCS.items():
        (DATASETS / relative_path).write_text(text, encoding="utf-8")
    for relative_path, (headers, rows) in CSV_ROWS.items():
        with (DATASETS / relative_path).open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(headers)
            writer.writerows(rows)
    for relative_path, payload in JSON_DOCS.items():
        (DATASETS / relative_path).write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")

    (DATASETS / "metadata" / "sources.json").write_text(
        json.dumps(METADATA, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    (DATASETS / "metadata" / "user_roles.json").write_text(
        json.dumps(USER_ROLES, indent=2, sort_keys=True),
        encoding="utf-8",
    )


def write_pdf(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pdf = canvas.Canvas(str(path), pagesize=letter)
    _, height = letter
    y = height - 72
    for paragraph in text.splitlines():
        line = paragraph.strip()
        if not line:
            y -= 14
            continue
        for wrapped in wrap_line(line, width=92):
            pdf.drawString(72, y, wrapped)
            y -= 14
            if y < 72:
                pdf.showPage()
                y = height - 72
    pdf.save()


def wrap_line(value: str, width: int) -> list[str]:
    words = value.split()
    lines: list[str] = []
    current: list[str] = []
    for word in words:
        candidate = " ".join([*current, word])
        if current and len(candidate) > width:
            lines.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
    if current:
        lines.append(" ".join(current))
    return lines


if __name__ == "__main__":
    main()
