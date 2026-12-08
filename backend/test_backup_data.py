import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend import database, models
from backend.backup_data import merge_backup_data


class BackupDataMergeTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine('sqlite:///:memory:')
        database.Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine)()
        self.data = {
            'HR_PASS': 'test-only',
            'EMP': [{
                'id': 'EMP001',
                'name': 'Test Employee',
                'org': 'Test Org',
                'branch': 'Test Branch',
                'designation': 'Tester',
                'phone': '',
                'email': '',
                'pass': 'test-password',
                'empWorkingHours': 240,
                'inactive': False,
            }],
            'PAY': {
                'January 2026': {
                    'records': [{
                        'empId': 'EMP001',
                        'month': 'January 2026',
                        'gross': 1000,
                        'netPayable': 900,
                        'paidAmount': 900,
                        'balanceAmount': 0,
                        'allowances': [{'type': 'travel', 'amount': 100}],
                    }]
                }
            },
            'LEAVE_APPS': [
                {
                    'id': 'leave-a',
                    'empId': 'EMP001',
                    'type': 'CL',
                    'fromDate': '2026-01-02',
                    'toDate': '2026-01-02',
                    'days': 1,
                    'status': 'approved',
                    'appliedOn': '02 Jan 2026',
                },
                {
                    'id': 'leave-b',
                    'empId': 'EMP001',
                    'type': 'CL',
                    'fromDate': '2026-01-02',
                    'toDate': '2026-01-02',
                    'days': 1,
                    'status': 'approved',
                    'appliedOn': '02 Jan 2026',
                },
            ],
            'EXPENSE_CLAIMS': [{
                'id': 'expense-a',
                'empId': 'EMP001',
                'category': 'travel',
                'amount': 100,
                'claimDate': '2026-01-03',
                'note': 'Test claim',
                'receiptRef': 'receipt',
                'addedOn': '03 Jan 2026',
            }],
            'ORGS': [{
                'id': 'org-1',
                'name': 'Test Org',
                'shortName': 'Test',
                'branches': [],
            }],
            'EMP_DOCS': [{
                'id': 'doc-a',
                'empId': 'EMP001',
                'type': 'photo',
                'fileName': 'photo.png',
                'fileType': 'image/png',
                'fileData': 'data:image/png;base64,' + ('a' * 4096),
                'note': 'test',
                'uploadedOn': '03 Jan 2026',
                'size': 4096,
            }],
        }

    def tearDown(self):
        self.session.close()
        self.engine.dispose()

    def test_merge_preserves_backup_fields_and_is_idempotent(self):
        first_counts = merge_backup_data(self.session, self.data)
        self.session.commit()
        second_counts = merge_backup_data(self.session, self.data)
        self.session.commit()

        self.assertEqual(first_counts, second_counts)
        self.assertEqual(self.session.query(models.Employee).count(), 1)
        self.assertEqual(self.session.query(models.PayrollRecord).count(), 1)
        self.assertEqual(self.session.query(models.LeaveApplication).count(), 2)
        self.assertEqual(self.session.query(models.ExpenseClaim).count(), 1)
        self.assertEqual(self.session.query(models.Organization).count(), 1)
        self.assertEqual(self.session.query(models.EmployeeDocument).count(), 1)

        employee = self.session.query(models.Employee).one()
        self.assertEqual(employee.extraData['empWorkingHours'], 240)
        self.assertFalse(employee.extraData['inactive'])

        payroll = self.session.query(models.PayrollRecord).one()
        self.assertEqual(payroll.recordData['allowances'], [{'type': 'travel', 'amount': 100}])

        document = self.session.query(models.EmployeeDocument).one()
        self.assertEqual(document.fileData, self.data['EMP_DOCS'][0]['fileData'])
        self.assertEqual(document.sourceId, 'doc-a')


if __name__ == '__main__':
    unittest.main()
