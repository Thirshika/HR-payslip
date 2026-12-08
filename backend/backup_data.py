from datetime import datetime
import re

try:
    from . import models
except ImportError:
    import models


def _parse_datetime(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    text = re.sub(r'\bSept\b', 'Sep', str(value).strip(), flags=re.IGNORECASE)
    try:
        parsed = datetime.fromisoformat(text.replace('Z', '+00:00'))
    except ValueError:
        for date_format in (
            '%d %b %Y',
            '%d %B %Y',
            '%d/%m/%Y',
            '%m/%d/%Y',
            '%d-%m-%Y',
            '%Y/%m/%d',
        ):
            try:
                parsed = datetime.strptime(text, date_format)
                break
            except ValueError:
                continue
        else:
            raise ValueError('Backup contains an unsupported date format')
    return parsed.replace(tzinfo=None)


def _find_by_source_id(db, model, source_id):
    if source_id is None:
        return None
    return db.query(model).filter(model.sourceId == str(source_id)).first()


def merge_backup_data(db, data):
    """Merge a full application backup into the database without deleting rows."""
    counts = {
        'employees': 0,
        'payrollRecords': 0,
        'leaveApplications': 0,
        'expenseClaims': 0,
        'organizations': 0,
        'employeeDocuments': 0,
        'attendanceRecords': 0,
    }

    employee_names = {
        employee['id']: employee.get('name', '')
        for employee in data.get('EMP', [])
        if employee.get('id')
    }
    employee_columns = set(models.Employee.__table__.columns.keys())

    for employee_data in data.get('EMP', []):
        values = {}
        extra_data = dict(employee_data.get('extraData') or {})
        for key, value in employee_data.items():
            column = 'emp_pass' if key == 'pass' else key
            if column in employee_columns and column != 'extraData':
                values[column] = value
            elif key != 'extraData':
                extra_data[key] = value
        values['extraData'] = extra_data

        for required in ('id', 'name', 'org', 'branch', 'designation', 'phone', 'email'):
            if required not in values or values[required] is None or (
                required == 'id' and not values[required]
            ):
                raise ValueError('Employee backup record is missing a required field')

        employee = db.query(models.Employee).filter(
            models.Employee.id == values['id']
        ).first()
        if employee:
            merged_extra_data = dict(employee.extraData or {})
            merged_extra_data.update(values.pop('extraData'))
            for key, value in values.items():
                setattr(employee, key, value)
            employee.extraData = merged_extra_data
        else:
            employee = models.Employee(**values)
            db.add(employee)
        counts['employees'] += 1

    known_payroll_fields = {
        'empId', 'month', 'gross', 'netPayable', 'paidAmount', 'balanceAmount'
    }
    for month, month_data in data.get('PAY', {}).items():
        for record in month_data.get('records', []):
            employee_id = record.get('empId')
            record_month = record.get('month') or month
            if not employee_id or not record_month:
                raise ValueError('Payroll backup record is missing an employee or month')
            record_data = {
                key: value for key, value in record.items()
                if key not in known_payroll_fields
            }
            existing = db.query(models.PayrollRecord).filter(
                models.PayrollRecord.empId == employee_id,
                models.PayrollRecord.month == record_month
            ).first()
            values = {
                'empId': employee_id,
                'month': record_month,
                'gross': record.get('gross', 0),
                'netPayable': record.get('netPayable', 0),
                'paidAmount': record.get('paidAmount', 0),
                'balanceAmount': record.get('balanceAmount', 0),
            }
            if existing:
                merged_data = dict(existing.recordData or {})
                merged_data.update(record_data)
                existing.recordData = merged_data
                for key, value in values.items():
                    setattr(existing, key, value)
            else:
                db.add(models.PayrollRecord(**values, recordData=record_data))
            counts['payrollRecords'] += 1

    for leave_data in data.get('LEAVE_APPS', []):
        source_id = leave_data.get('id')
        leave = _find_by_source_id(db, models.LeaveApplication, source_id)
        leave_type = leave_data.get('leaveType') or leave_data.get('type')
        employee_id = leave_data.get('empId')
        values = {
            'empId': employee_id,
            'empName': leave_data.get('empName') or employee_names.get(employee_id),
            'leaveType': leave_type,
            'fromDate': leave_data.get('fromDate'),
            'toDate': leave_data.get('toDate'),
            'days': leave_data.get('days', 0),
            'reason': leave_data.get('reason'),
            'status': leave_data.get('status', 'Pending'),
            'appliedOn': _parse_datetime(leave_data.get('appliedOn')),
            'approvedBy': leave_data.get('approvedBy'),
            'approvedOn': _parse_datetime(leave_data.get('approvedOn')),
            'sourceId': str(source_id) if source_id is not None else None,
        }
        if not values['empId'] or not values['empName'] or not values['leaveType']:
            raise ValueError('Leave backup record is missing required employee or leave details')
        if not leave and source_id is None:
            leave = db.query(models.LeaveApplication).filter(
                models.LeaveApplication.empId == values['empId'],
                models.LeaveApplication.leaveType == values['leaveType'],
                models.LeaveApplication.fromDate == values['fromDate'],
                models.LeaveApplication.toDate == values['toDate']
            ).first()
        if leave:
            for key, value in values.items():
                setattr(leave, key, value)
        else:
            db.add(models.LeaveApplication(**values))
        counts['leaveApplications'] += 1

    for expense_data in data.get('EXPENSE_CLAIMS', []):
        source_id = expense_data.get('id')
        expense = _find_by_source_id(db, models.ExpenseClaim, source_id)
        employee_id = expense_data.get('empId')
        values = {
            'empId': employee_id,
            'empName': expense_data.get('empName') or employee_names.get(employee_id),
            'category': expense_data.get('category'),
            'amount': expense_data.get('amount', 0),
            'description': expense_data.get('description') or expense_data.get('note'),
            'claimDate': expense_data.get('claimDate'),
            'status': expense_data.get('status', 'Pending'),
            'receiptUrl': expense_data.get('receiptUrl') or expense_data.get('receiptRef'),
            'appliedOn': _parse_datetime(
                expense_data.get('appliedOn') or expense_data.get('addedOn')
            ),
            'approvedBy': expense_data.get('approvedBy'),
            'approvedOn': _parse_datetime(expense_data.get('approvedOn')),
            'payrollMonth': expense_data.get('payrollMonth'),
            'sourceId': str(source_id) if source_id is not None else None,
        }
        if not values['empId'] or not values['empName'] or not values['category'] or not values['claimDate']:
            raise ValueError('Expense backup record is missing required employee or claim details')
        if not expense and source_id is None:
            expense = db.query(models.ExpenseClaim).filter(
                models.ExpenseClaim.empId == values['empId'],
                models.ExpenseClaim.category == values['category'],
                models.ExpenseClaim.claimDate == values['claimDate'],
                models.ExpenseClaim.amount == values['amount']
            ).first()
        if expense:
            for key, value in values.items():
                setattr(expense, key, value)
        else:
            db.add(models.ExpenseClaim(**values))
        counts['expenseClaims'] += 1

    for org_data in data.get('ORGS', []):
        organization = db.query(models.Organization).filter(
            models.Organization.id == org_data.get('id')
        ).first()
        if organization:
            for key in models.Organization.__table__.columns.keys():
                if key in org_data:
                    setattr(organization, key, org_data[key])
        else:
            db.add(models.Organization(**{
                key: value for key, value in org_data.items()
                if key in models.Organization.__table__.columns.keys()
            }))
        counts['organizations'] += 1

    for document_data in data.get('EMP_DOCS', []):
        source_id = document_data.get('id')
        doc_type = document_data.get('docType') or document_data.get('type')
        employee_id = document_data.get('empId')
        document = _find_by_source_id(db, models.EmployeeDocument, source_id)
        if not document and source_id is None:
            document = db.query(models.EmployeeDocument).filter(
                models.EmployeeDocument.empId == employee_id,
                models.EmployeeDocument.docType == doc_type
            ).first()
        values = {
            'empId': employee_id,
            'docType': doc_type,
            'fileName': document_data.get('fileName'),
            'fileUrl': document_data.get('fileUrl'),
            'uploadedAt': _parse_datetime(document_data.get('uploadedAt')),
            'fileSize': document_data.get('fileSize', document_data.get('size')),
            'sourceId': str(source_id) if source_id is not None else None,
            'fileData': document_data.get('fileData'),
            'fileType': document_data.get('fileType'),
            'note': document_data.get('note'),
            'uploadedOn': document_data.get('uploadedOn'),
        }
        if not values['empId'] or not values['docType'] or not values['fileName']:
            raise ValueError('Employee document backup record is missing required metadata')
        if document:
            for key, value in values.items():
                setattr(document, key, value)
        else:
            db.add(models.EmployeeDocument(**values))
        counts['employeeDocuments'] += 1

    for month, employees in data.get('ATT_DATA', {}).items():
        for employee_id, attendance_data in employees.items():
            attendance = db.query(models.AttendanceData).filter(
                models.AttendanceData.month == month,
                models.AttendanceData.empId == employee_id
            ).first()
            values = {
                'month': month,
                'empId': employee_id,
                'presentDays': attendance_data.get('presentDays', 0),
                'absentDays': attendance_data.get('absentDays', 0),
                'holidays': attendance_data.get('holidays', 0),
                'halfDays': attendance_data.get('halfDays', 0),
                'overtimeHours': attendance_data.get('overtimeHours', 0),
                'remarks': attendance_data.get('remarks'),
                'otherExpenses': attendance_data.get('otherExpenses', 0),
            }
            if attendance:
                for key, value in values.items():
                    setattr(attendance, key, value)
            else:
                db.add(models.AttendanceData(**values))
            counts['attendanceRecords'] += 1

    if 'HR_PASS' in data:
        setting = db.query(models.SystemSettings).filter(
            models.SystemSettings.key == 'hr_password'
        ).first()
        if setting:
            setting.value = data['HR_PASS']
            setting.updatedAt = datetime.now()
        else:
            db.add(models.SystemSettings(
                key='hr_password',
                value=data['HR_PASS'],
                updatedAt=datetime.now()
            ))

    db.flush()
    return counts
