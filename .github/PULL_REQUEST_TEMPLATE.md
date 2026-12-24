## Summary
<!-- Briefly describe what this PR changes and why. -->

Fixes #

## Type of Change
- [ ] Bug fix
- [ ] New feature
- [ ] Documentation / examples
- [ ] Security / tooling / CI

## Checklist
- [ ] `.venv/bin/python -m unittest discover -s tests -v` passes offline in `mock` mode
- [ ] `node --check frontend/app.js` passes cleanly
- [ ] No secrets, `.env` entries, or personal `data/scans.json` rows are included
- [ ] Pricing / fee math stays deterministic inside `backend/pricing.py` (no fabricated precision scores)
- [ ] Documentation / `CHANGELOG.md` updated if user-facing behavior changed
