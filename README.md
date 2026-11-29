# AgriWise (Round 2 prototype)

Skeleton milestone only (PLAN.md section 5a). No field drawing, consent screens, voice or answers yet.

## Run

The mode must always be chosen explicitly. There is no default.

| Mode | Command |
|---|---|
| Demo (keyless) | `docker compose -f docker-compose.yml -f compose.demo.yaml up --build` |
| Real-data | `docker compose -f docker-compose.yml -f compose.real.yaml up --build` (needs a local `config/real.env`; exits until a satellite provider is approved) |

Open http://localhost:8088. Host port 8088 maps to the web container's internal port 8080. The API listens on port 8000 inside the Compose network only. In demo mode, a DEMO MODE banner is shown on every screen.

With no mode, or an invalid one, the API exits with an error and the web app shows "Service unavailable".

## Tests

```
docker compose -f docker-compose.yml -f compose.demo.yaml run --rm api python -m pytest
```

## Limitations

- Demo data is sample data and never meets the real-data target.
- The map is a placeholder until the bundled map licence is verified.
- Session data is held in memory only and is deleted two hours after the last farmer action, on Delete, or on restart.
