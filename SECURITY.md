# Security

## Report a vulnerability

Report it privately. Do not open a public issue.

- Use GitHub's private vulnerability reporting: the Security tab of this repository, then "Report a vulnerability".
- If that is not available, contact the repository owner through their GitHub profile and ask for a private channel.

Please include:

- what you found and where (file, command or case id)
- steps to reproduce it
- what an attacker could do with it

Do not include real tokens, keys or customer data. Redact them.

## What to expect

- We confirm receipt within 7 days.
- We tell you whether we accept the report and how we plan to fix it.
- We credit you in the fix notes if you want that.

## Scope

citelab is a test harness. It sends requests to the providers you point it at. Reports about these are in scope:

- the harness leaking tokens, keys or private paths into logs, run output or commits
- the harness writing to a target that is not marked scratch
- the fake provider or CLI running code or reading files you did not ask for

Vulnerabilities in a provider under test belong to that provider. Report them to its owner.
