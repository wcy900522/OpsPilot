# Credential Incident Closure

Status: **Open / Git history cleanup completed; credential rotation evidence pending**.

2026-09-16: the identified dump blob was removed from GitHub `main`, `v0.2.0`
and `v0.3.0` through a verified history rewrite. An independent fresh clone
could not resolve the blob or find a reachable commit containing it. Existing
clones, forks, caches, artifacts and backups still require owner-led cleanup;
this does not establish that any exposed cloud, CI or user credential was
rotated.

The historical dump and infrastructure inventory are not reproduced here. The
closure sequence is mandatory:

1. Build a redacted inventory of credential type, account/asset identifier,
   owner and status.
2. Rotate every affected cloud key, CI token, webhook secret and user password.
3. Test each old credential for actual failure and investigate cloud, CI and
   login activity from 2026-07-06 through completion.
4. In a separately approved change window, remove the target Git blob from all
   branches/tags and force-update remotes.
5. Check forks, mirrors, CI caches/artifacts, backups and image layers.
6. Notify clone holders to delete old copies and re-clone.

Required evidence: redacted ledger, old-credential failure records, activity
investigation, history-cleaning result, remote exposure checklist and notices.
Until all evidence is attached, P0-03 remains open.
