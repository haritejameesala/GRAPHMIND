# PostgreSQL schema

GraphMind schema changes are managed by versioned SQL files in
`backend/app/db/migrations/`.

The backend applies pending migrations automatically when it starts. This keeps
local Docker Compose and separately deployed PostgreSQL instances on the same
schema path. The database image must provide the pgvector extension; the
recommended Railway PostgreSQL template includes it.

Do not add a second copy of schema definitions under this directory. Add the
next numbered migration under `backend/app/db/migrations/` instead.
