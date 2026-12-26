---
name: madar-release
description: Validate a MADAR release, confirm rollback and separate preview verification from hosted deployment.
---
Read RECOVERY.md. Record the exact base SHA and create an independent rollback ref. Run git diff --check and python -m unittest discover from server with test dependencies installed. Review the changed path list and exclude private data. Verify the intended commit on GitHub and Render separately. Record the results in TEST_REPORT.md and leave production blocked until its independent controls pass.
