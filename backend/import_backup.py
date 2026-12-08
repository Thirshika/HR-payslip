#!/usr/bin/env python
"""Merge a full application backup into the configured database."""

import json
import sys
from pathlib import Path

import database
from backup_data import merge_backup_data
from migrate_database import migrate_database


def import_backup(backup_file_path):
    backup_path = Path(backup_file_path)
    with backup_path.open('r', encoding='utf-8-sig') as backup_file:
        backup_data = json.load(backup_file)

    if not isinstance(backup_data, dict) or not isinstance(backup_data.get('EMP'), list):
        raise ValueError('Invalid backup file: expected an application backup object')

    db = database.SessionLocal()
    try:
        migrate_database()
        database.Base.metadata.create_all(bind=database.engine)
        counts = merge_backup_data(db, backup_data)
        db.commit()
        print('Backup imported successfully.')
        for key, count in counts.items():
            print(f'{key}: {count}')
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python backend\\import_backup.py <backup.json>')
    import_backup(sys.argv[1])
