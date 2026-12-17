"""Synthetic tests for byte layouts observed in gateway/manager binaries.

These tests verify offsets and transformations only; they do not establish
authentication semantics or compatibility with a live game service.
"""
import unittest

from .manager_login import build_manager_request, extract_account_query_fields


class ManagerLoginLayoutTests(unittest.TestCase):
    def setUp(self):
        self.client = bytearray(196)
        self.client[0:2] = b"\x01\x00"
        for start, end, fill in (
            (2, 53, b"A"), (53, 73, b"B"), (76, 80, b"C"),
            (80, 84, b"D"), (84, 88, b"E"), (88, 92, b"F"),
            (92, 143, b"G"), (143, 194, b"H"),
        ):
            self.client[start:end] = fill * (end - start)

    def test_gateway_translation_preserves_observed_fields(self):
        session = b"session!"
        peer_word = 0x12345678
        extra_word = 0x90abcdef
        request = build_manager_request(bytes(self.client), session, peer_word, extra_word)

        self.assertEqual(len(request), 208)
        self.assertEqual(request[0:2], b"\x02\x00")
        self.assertEqual(request[2:52], b"A" * 50)
        self.assertEqual(request[52], 0)
        self.assertEqual(request[53:73], b"B" * 20)
        self.assertEqual(request[73], 0)
        self.assertEqual(request[76:80], b"C" * 4)
        self.assertEqual(request[80:84], b"E" * 4)
        self.assertEqual(request[84:88], b"\x78\x56\x34\x12")
        self.assertEqual(request[88:92], b"F" * 4)
        self.assertEqual(request[92:100], session)
        self.assertEqual(request[100:151], b"G" * 51)
        self.assertEqual(request[151:201], b"H" * 50)
        self.assertEqual(request[201], 0)
        self.assertEqual(request[204:208], b"\xef\xcd\xab\x90")

    def test_query_fields_follow_observed_manager_offsets(self):
        manager = bytearray(208)
        manager[0:2] = b"\x02\x00"
        manager[2:7] = b"acct\0"
        manager[53:69] = bytes(range(16))
        manager[151:159] = b"device\0\0"

        fields = extract_account_query_fields(bytes(manager))
        self.assertEqual(fields.account, b"acct")
        self.assertEqual(fields.password_md5_hex, "000102030405060708090a0b0c0d0e0f")
        self.assertEqual(fields.device_id, b"device")
        self.assertNotIn("acct", repr(fields))
        self.assertNotIn("device", repr(fields))

    def test_rejects_wrong_message_shapes(self):
        with self.assertRaises(ValueError):
            build_manager_request(bytes(196), b"session!", 0, 0)
        with self.assertRaises(ValueError):
            extract_account_query_fields(bytes(208))


if __name__ == "__main__":
    unittest.main()
