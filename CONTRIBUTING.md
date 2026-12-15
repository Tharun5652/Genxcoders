# Contributing to RetailMind AI

Thanks for your interest. This is a team hackathon prototype maintained in a standalone repository. The original project and contributors are credited in the README and Git history. Original software is licensed under [MIT](LICENSE); contributions must be yours to license under MIT. Retail data and third-party materials remain excluded (see [data notice](data/LICENSE-NOTICE.md)).

## Development workflow

1. Review the [README](README.md) and [roadmap](ROADMAP.md).
2. Set up your own development database and synthetic retail data; never use shared production credentials or real store files.
3. Create a focused branch, for example `fix/import-validation`.
4. Make a small change, document its purpose, and run relevant checks.
5. Open a pull request against this repository with a description, test evidence, known limitations and screenshots for visual changes. Do not open a PR containing secrets or real business records.

For non-sensitive bugs, use GitHub Issues when enabled. Include expected behavior, actual behavior, minimal reproduction steps, versions and sanitized logs. For vulnerabilities use [SECURITY.md](SECURITY.md).

## Validation checklist

- Frontend: `cd frontend && npm ci && npm run build`.
- Backend: from `backend`, with Python dependencies installed, run `python -m compileall -q app scripts`.
- Start both services and verify the backend health endpoint.
- With synthetic fixtures, check sign-in, assigned store scope, inventory import, replenishment, order progression and Excel export as relevant.
- Check that unauthorized roles cannot access restricted actions or records. Test only systems you own or are authorized to use.
- Report exactly what was tested and what was not; build checks alone do not establish correctness.

## Coding practices

Keep secrets in local environment files; use placeholders in examples. Preserve existing API contracts unless a change is documented. Validate imported values and authorization server-side, keep migration changes reviewable, and avoid unrelated formatting changes.

Please be respectful, give credit to contributors and report results accurately. Never attach confidential spreadsheets, personal information, access tokens or credentials to an issue or PR.
