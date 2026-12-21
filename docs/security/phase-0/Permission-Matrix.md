# Phase 0 Permission Matrix

| Domain | Anonymous | Viewer | Operator | Admin | Object scope |
|---|---:|---:|---:|---:|---|
| Login | allow | allow | allow | allow | account + trusted IP rate limit |
| User read | 401 | permission | permission | allow | control-plane |
| User profile update | 401 | permission | permission | allow | target role level <= actor |
| User status | 401 | `user:disable` | `user:disable` | allow | target role level <= actor; no self/last-admin disable |
| Role assignment | 401 | deny | deny | `user:assign_role` + admin floor | target role <= actor; no self |
| Password reset | 401 | deny | deny | `user:reset_password` + admin floor | target role <= actor; no self |
| Self password change | 401 | own authenticated session | own authenticated session | own authenticated session | old password required |
| Automation use | 401 | coarse feature permission | coarse feature permission | allow | every target requires `execute`; any denied target rejects whole request |
| Automation approval | 401 | deny unless `automation_approval:manage` | deny unless `automation_approval:manage` | allow | approver != requester; requester's grants, script and snapshot rechecked |
| Release WebSocket | 1008 | permission + owner | permission + owner | allow | release creator/approver/application owner |
| Deployment WebSocket | 1008 | `k8s:read` + grant | `k8s:read` + grant | allow | cluster and namespace grant |
| User event WebSocket | 1008 | own channel | own channel | any existing user channel | fixed typed channel |

All unauthorized WebSocket object/channel requests close with code `1008`.
`admin` is a built-in role level 80; `operator` 50; `viewer` 10; custom roles
default to level 10 and cannot satisfy an admin floor by name.

2026-09-14: after an administrative reset, `must_change_password=true` overrides
all roles, including admin. A fresh authenticated session may only query
`GET /auth/me` (empty permissions), change its own password using either alias,
or log out. Business HTTP requests and token refresh return 403 with
`password_change_required`; WebSocket authentication and continued sessions fail.
Successful self-service change clears the flag and revokes all existing tokens.
The three allowed mutating paths still require authentication (anonymous = 401).
