# Runbook

## Local development

- Start: `make dev`
- Stop: `make down`
- API health: `GET http://localhost:8000/api/v1/health`
- Web: `http://localhost:3000`

The initial Compose stack is for development only. It has no production backup,
restore, monitoring, or key-rotation procedures. These must be added and
validated before production use.
