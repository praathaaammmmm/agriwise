# Contributing to AgriWise

## Owners

| Area | Owner | Covers |
|---|---|---|
| `web/` | A | Frontend, voice, video, pitch deck |
| `api/` | B | API, geospatial, Compose, repository |

Changes that cross both areas are agreed by both owners.

## Where things live

| Need | File |
|---|---|
| How to run the app | [README.md](README.md) |
| Scope, status and approved decisions | [PLAN.md](PLAN.md) (decision log in section 10) |
| Design, data flow and API contracts | [ARCHITECTURE.md](ARCHITECTURE.md) |
| Evidence, safety, privacy and wording rules | [GUARDRAILS.md](GUARDRAILS.md) |
| Rules for Claude | [CLAUDE.md](CLAUDE.md) |

## Code boundaries

- `web/` calls only AgriWise's own API (`/api`). It never decides provenance or applies safety rules.
- `api/app/providers/` is the only code that calls external services, and only approved providers.
- `api/app/domain/` holds rules (for example, session expiry) and makes no external calls.
- Deferred folders listed in PLAN.md are created only in the milestone that needs them.

## Run and test

```
docker compose -f docker-compose.yml -f compose.demo.yaml up --build
docker compose -f docker-compose.yml -f compose.demo.yaml run --rm --no-deps api python -m pytest
```

Always choose a mode explicitly. Never commit `config/real.env` or any secrets.

## Before a demo

Run the pre-demo checklist in GUARDRAILS.md section 11.
