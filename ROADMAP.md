# Project roadmap

Proposed maintenance priorities for RetailMind AI. Items are not commitments to a release date and are not completed unless explicitly verified.

| Priority | Work item | Acceptance criteria |
| --- | --- | --- |
| P0 | Review dataset publication rights | MIT licensing for original software is recorded; confidential data still requires review and appropriate handling |
| P0 | Review credential exposure | Authorized maintainer confirms remediation and reviews access logs |
| P0 | Create synthetic demo fixtures | Local setup works without real retail records or production access |
| P1 | Add build and unit-test automation | Frontend build and inventory calculation tests run reproducibly |
| P1 | Test import validation | Invalid headers, duplicate SKUs and malformed quantities have regression coverage |
| P1 | Test authorization | Restricted endpoints and cross-store access are rejected in a dedicated test environment |
| P1 | Improve installation documentation | Fresh development installation verified on Windows and one Unix-like platform |
| P2 | Improve forecasting evaluation | Document baseline comparisons, error metrics and limitations |
| P2 | Improve accessibility | Keyboard navigation, contrast and mobile layouts reviewed |
| P2 | Prepare a release | Document tested changes, known issues and reproducible setup |

## How progress is tracked

Use genuine issues, pull requests and release notes once the maintainers agree on scope. Link test evidence and document unresolved limitations. Community adoption should be earned through useful releases, clear documentation and responsive maintenance, not artificial engagement.
