# Database assets

The executable PostgreSQL schema is maintained by Django migrations under each `backend/apps/*/migrations/` directory. This avoids a second, drifting SQL source of truth.

Use:

```bash
cd backend
python manage.py showmigrations
python manage.py migrate --plan
python manage.py sqlmigrate students 0001
```

The relational ER diagram and critical constraints are documented in [`docs/DATABASE.md`](../docs/DATABASE.md). Production uses PostgreSQL; SQLite is accepted only for isolated local smoke tests and the fast unit-test profile.
