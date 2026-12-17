import unittest

from identity.proxy_bridge import handle_query
from identity.legacy_proxy_response import parse_legacy_proxy_response


class Store:
    def verify(self, username, password):
        return username == 'test-user' and password == 'test-password'


class ProxyBridgeTests(unittest.TestCase):
    def test_valid_identity_yields_parseable_game_credentials(self):
        body = handle_query(Store(), 'sid=test-password&userId=test-user&centerType=a4399&version=1.2.3',
                            allowed_center_types=frozenset({'a4399'}))
        result = parse_legacy_proxy_response(body.decode())
        self.assertTrue(result.successful)
        self.assertEqual((result.account, result.password), ('test-user', 'test-password'))

    def test_wrong_credentials_or_platform_are_rejected(self):
        for query in ('sid=wrong&userId=test-user&centerType=a4399&version=1.2.3',
                      'sid=test-password&userId=test-user&centerType=other&version=1.2.3'):
            self.assertNotEqual(handle_query(Store(), query, allowed_center_types=frozenset({'a4399'})),
                                b'error=0;test-user;test-password;')

    def test_backend_failure_does_not_leak_exception(self):
        class Broken:
            def verify(self, *_args):
                raise RuntimeError('sensitive')
        result = handle_query(Broken(), 'sid=test-password&userId=test-user&centerType=a4399&version=1.2.3',
                              allowed_center_types=frozenset({'a4399'}))
        self.assertEqual(result, b'error=3;')


if __name__ == '__main__':
    unittest.main()
