import unittest

from identity.legacy_proxy_response import parse_legacy_proxy_response


class LegacyProxyResponseTests(unittest.TestCase):
    def test_success_fields_and_extra_info(self):
        response = parse_legacy_proxy_response(
            "error=0;gateway-account;synthetic-password;role=3;zone=a=b")
        self.assertTrue(response.successful)
        self.assertEqual(response.status, "0")
        self.assertEqual(response.account, "gateway-account")
        self.assertEqual(response.password, "synthetic-password")
        self.assertEqual(response.extra_info, {"role": "3", "zone": "a=b"})

    def test_duplicate_extra_info_keeps_first_value(self):
        response = parse_legacy_proxy_response(
            "error=0;account;password;realm=first;realm=second")
        self.assertEqual(response.extra_info, {"realm": "first"})

    def test_nonzero_status_has_no_success_payload(self):
        response = parse_legacy_proxy_response("error=2;invalid session")
        self.assertFalse(response.successful)
        self.assertEqual(response.status, "2")
        self.assertIsNone(response.account)
        self.assertIsNone(response.password)

    def test_malformed_success_is_rejected(self):
        for body in ("error=0;account;password", "error=0;account;password;bad-extra",
                     "error=;account;password;role=3", "prefix error=0;account;password;role=3"):
            with self.subTest(body=body):
                with self.assertRaises(ValueError):
                    parse_legacy_proxy_response(body)

    def test_noncanonical_zero_is_not_success(self):
        response = parse_legacy_proxy_response("error=00;account;password;role=3")
        self.assertFalse(response.successful)
        self.assertIsNone(response.account)
        self.assertIsNone(response.password)

    def test_non_text_is_rejected(self):
        with self.assertRaises(TypeError):
            parse_legacy_proxy_response(b"error=0;account;password;role=3")


if __name__ == "__main__":
    unittest.main()
