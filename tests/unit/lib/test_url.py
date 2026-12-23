from unittest import TestCase
from gitmostwanted.lib.url import Url, is_same_host


class LibUrlTestCase(TestCase):
    def test_strip_spaces(self):
        self.assertEqual(str(Url(' https://example.com ')), 'https://example.com')

    def test_restore_schema(self):
        self.assertEqual(str(Url('httpexample.com')), 'http://httpexample.com')

    def test_reject_unsafe_schema(self):
        for url in ['javascript://%0aalert(1)', 'data://text/html,x', 'ftp://example.com']:
            self.assertRaises(ValueError, Url, url)

    def test_is_same_host(self):
        for url in ['/', '/top/?a=1', 'relative', 'https://example.com/x', 'http://example.com']:
            self.assertTrue(is_same_host(url, 'example.com'), url)
        for url in [
            'https://evil.com/', '//evil.com', '/\\evil.com', 'https:evil.com',
            'javascript:alert(1)', '/\t/evil.com', '///evil.com', '////evil.com', '//[', 'http://['
        ]:
            self.assertFalse(is_same_host(url, 'example.com'), url)
