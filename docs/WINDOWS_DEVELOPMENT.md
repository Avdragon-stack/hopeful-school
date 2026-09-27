# Windows development setup

Install **Python 3.11+**, **Node.js 22 LTS**, **Git**, and **PostgreSQL 16/17**. During PostgreSQL installation remember the local `postgres` password and keep port 5432. The commands below assume the repository is at `C:\src\hopeful-school`.

## PostgreSQL database

Open SQL Shell (`psql`) and run:

```sql
CREATE USER hga_school WITH PASSWORD 'change-this-local-password';
CREATE DATABASE hga_school OWNER hga_school;
```

## PowerShell

```powershell
cd C:\src
git clone <repository-url> hopeful-school
cd hopeful-school
Copy-Item .env.example .env
# Edit .env: DATABASE_URL=postgresql://hga_school:change-this-local-password@localhost:5432/hga_school
# For local HTTP also set DJANGO_DEBUG=true, SECURE_SSL_REDIRECT=false,
# DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1 and trusted origins to http://localhost:3000.
python -m venv .venv
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
cd backend
python manage.py migrate
python manage.py createsuperuser
# Optional development-only labelled data:
python manage.py seed_demo
python manage.py runserver 0.0.0.0:8000
```

Open a second PowerShell window:

```powershell
cd C:\src\hopeful-school\frontend
Copy-Item .env.example .env.local
# .env.local should contain BACKEND_URL=http://127.0.0.1:8000
npm install
npm run dev
```

Open Chrome at `http://localhost:3000`. API documentation is at `http://localhost:8000/api/docs/`.

## Command Prompt (cmd.exe)

```bat
cd /d C:\src
git clone <repository-url> hopeful-school
cd hopeful-school
copy .env.example .env
python -m venv .venv
call .venv\Scripts\activate.bat
pip install -r backend\requirements.txt
cd backend
python manage.py migrate
python manage.py createsuperuser
python manage.py seed_demo
python manage.py runserver 0.0.0.0:8000
```

Open another Command Prompt:

```bat
cd /d C:\src\hopeful-school\frontend
copy .env.example .env.local
npm install
npm run dev
```

Open Chrome: `start chrome http://localhost:3000`

## Tests

PowerShell or Command Prompt from the repository:

```text
.venv\Scripts\python -m pytest backend
cd frontend
npm run typecheck
npm run build
```
