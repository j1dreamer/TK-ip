import unittest
from unittest.mock import MagicMock, patch

from identity.legacy_mysql import LegacyMySQLLoginStore


class LegacyLoginTests(unittest.TestCase):
    def setUp(self):
        self.connection = MagicMock()
        self.connection.cursor.return_value.fetchall.return_value = [(None,)]
        self.store = LegacyMySQLLoginStore(lambda: self.connection)
        self.row = ['synthetic', 'synthetic-hash', 0, None, None, None,
                    None, None, None, None, None, 0, '', 2, '']

    def verify_with_row(self, row):
        with patch('identity.legacy_mysql.lookup_account', return_value=[row]):
            return self.store.verify('synthetic', 'test-only')

    def test_valid_synthetic_row_and_connection_closed(self):
        self.assertTrue(self.verify_with_row(self.row))
        self.connection.close.assert_called_once()

    def test_mysql_bit_zero_accepted_and_one_rejected(self):
        row = self.row.copy()
        row[11] = b'\x00'
        self.assertTrue(self.verify_with_row(row))
        row[11] = b'0'
        self.assertTrue(self.verify_with_row(row))
        row[11] = b'\x01'
        self.assertFalse(self.verify_with_row(row))
        row[11] = b'1'
        self.assertFalse(self.verify_with_row(row))

    def test_restricted_accounts_fail_closed(self):
        for index, value in ((4, 'expiry'), (6, 'ip'), (7, 'mask'),
                             (8, 'secondary'), (10, 'lock'), (11, 1),
                             (12, 'id'), (13, 1), (14, 'guard')):
            with self.subTest(index=index):
                row = self.row.copy()
                row[index] = value
                self.assertFalse(self.verify_with_row(row))

    def test_device_bound_account_is_rejected(self):
        self.connection.cursor.return_value.fetchall.return_value = [('device',)]
        with patch('identity.legacy_mysql.lookup_account') as lookup:
            self.assertFalse(self.store.verify('synthetic', 'test-only'))
            lookup.assert_not_called()


if __name__ == '__main__':
    unittest.main()
