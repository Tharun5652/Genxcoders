# Security and responsible disclosure

RetailMind AI is a development prototype. No security audit, production SLA or supported release window is claimed.

## Reporting a vulnerability

Contact the repository maintainer privately through a verified contact channel. If GitHub private vulnerability reporting is enabled, use the repository Security tab. Do not file public issues containing exploit details, tokens, personal data or confidential records. If no private channel is available, ask the maintainer to establish one before sharing sensitive details.

Include a concise description, affected component, reproduction steps using a system you control, potential impact and suggested mitigation. Do not access data or accounts without authorization.

## Maintainer checklist

- Review the previously documented possible exposure of Supabase credentials. Rotate affected credentials if not already done, redeploy authorized services and review access logs.
- Keep service-role keys, JWT secrets, SMTP passwords and captcha secrets on the backend only. Never include them in frontend environment variables or screenshots.
- Use a disposable development project for testing and verify server-side authorization and row-level security for every role.
- Review existing retail spreadsheets and historical commits for confidential information and publication rights. Replace with synthetic fixtures and coordinate appropriate history cleanup if needed; deleting files from the latest commit alone does not remove their history.
- Review dependency vulnerabilities and production configuration before deployment.

These recommendations are not evidence that remediation has already occurred.
