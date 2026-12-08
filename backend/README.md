# Backend SQL Database Setup

This backend uses SQLAlchemy with PostgreSQL by default.

## How it connects

- `backend/database.py` creates a SQLAlchemy engine:
  - default: `postgresql+psycopg2://admin:password@localhost:5432/hr_pay_db`
- `backend/models.py` defines the ORM tables:
  - `Employee`
  - `PayrollRecord`
- `backend/main.py` uses `Depends(get_db)` to inject a database session into API routes.

## Using .env

The backend can read the database URL from `backend/.env`.

Example `backend/.env`:

```env
SQLALCHEMY_DATABASE_URL=postgresql+psycopg2://user:password@localhost:5432/hr_pay_db
```

## Running the backend

1. Install dependencies:
   ```bash
   python -m pip install -r backend/requirements.txt
   ```
2. Start the API:
   ```bash
   cd backend
   python -m uvicorn main:app --reload
   ```

## Importing a full backup

From the repository root, run:

```powershell
python backend\import_backup.py "C:\path\to\TATTI_Backup.json"
```

The importer applies the required additive schema migration and merges backup
records into the database configured in `backend/.env`. Matching records are
updated; records not present in the backup are not deleted. Confirm the
configured database is the intended target before running the import.

## Notes

- If you do not set `SQLALCHEMY_DATABASE_URL`, the backend uses the default PostgreSQL URL shown above.
- The new SQL-backed routes are:
  - `GET /api/employees`
  - `GET /api/payroll/{month}`
  - `POST /api/employee`
- The login route is still hardcoded in `backend/main.py` and should be replaced with proper auth later.
