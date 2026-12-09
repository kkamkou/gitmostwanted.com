from unittest import TestCase
from gitmostwanted.lib.github import api
from responses import matchers
import requests
import responses
import json


class GithubApiTestCase(TestCase):
    @responses.activate
    def test_understand_repo_info(self):
        responses.add(
            responses.GET, 'https://api.github.com/repos/kkamkou/gitmostwanted.com', status=200,
            body=json.dumps(self._body_repo_info()), content_type='application/json'
        )
        self.assertTupleEqual(
            api.repo_info('kkamkou/gitmostwanted.com'), (self._body_repo_info(), 200)
        )
        responses.add(
            responses.GET, 'https://api.github.com/repos/nobody/nothing', status=404,
            body=json.dumps(self._body_not_found()), content_type='application/json'
        )
        self.assertTupleEqual(api.repo_info('nobody/nothing'), (None, 404))

    @responses.activate
    def test_understand_rate_limit(self):
        responses.add(
            responses.GET, 'https://api.github.com/rate_limit', status=200,
            body=json.dumps(self._body_rate_limit()), content_type='application/json'
        )
        self.assertTupleEqual(api.rate_limit(), (self._body_rate_limit(), 200))

    @responses.activate
    def test_fetch_http_error(self):
        responses.add(
            responses.GET, 'https://api.github.com/error_endpoint', status=500,
            body='Internal Server Error'
        )
        data, code = api.fetch('error_endpoint')
        self.assertIsNone(data)
        self.assertEqual(code, 500)

    @responses.activate
    def test_fetch_network_error(self):
        responses.add(
            responses.GET, 'https://api.github.com/broken',
            body=requests.ConnectionError('boom')
        )
        self.assertTupleEqual(api.fetch('broken'), (None, 0))

    @responses.activate
    def test_fetch_rate_limited(self):
        responses.add(
            responses.GET, 'https://api.github.com/limited', status=403,
            headers={'X-RateLimit-Remaining': '0'}, body='{}'
        )
        self.assertTupleEqual(api.fetch('limited'), (None, 429))

    @responses.activate
    def test_user_starred_paginates(self):
        url = 'https://api.github.com/user/starred'
        page1 = [{'full_name': 'org/r{}'.format(i)} for i in range(100)]
        page2 = [{'full_name': 'org/last'}]
        for page, body in ((1, page1), (2, page2)):
            responses.add(
                responses.GET, url, status=200, json=body,
                match=[matchers.query_param_matcher({'per_page': '100', 'page': str(page)})]
            )
        starred, code = api.user_starred('token')
        self.assertEqual(code, 200)
        self.assertEqual(len(starred), 101)
        self.assertEqual(starred[-1]['full_name'], 'org/last')

    @responses.activate
    def test_user_starred_fails_if_any_page_fails(self):
        url = 'https://api.github.com/user/starred'
        responses.add(
            responses.GET, url, status=200, json=[{'full_name': 'x/y'}] * 100,
            match=[matchers.query_param_matcher({'per_page': '100', 'page': '1'})]
        )
        responses.add(
            responses.GET, url, status=500, body='err',
            match=[matchers.query_param_matcher({'per_page': '100', 'page': '2'})]
        )
        self.assertTupleEqual(api.user_starred('token'), (None, 500))

    def _body_rate_limit(self):
        return {
            'resources': {
                'search': {'limit': 30, 'remaining': 30, 'reset': 1441014241},
                'core': {'limit': 5000, 'remaining': 4999, 'reset': 1441016777}
            },
            'rate': {'limit': 5000, 'remaining': 4999, 'reset': 1441016777}
        }

    def _body_repo_info(self):
        return {
            'id': 31981526,
            'name': 'gitmostwanted.com',
            'full_name': 'kkamkou/gitmostwanted.com',
            'html_url': 'https://github.com/kkamkou/gitmostwanted.com',
            'description': 'Advanced explorer of github.com',
            'watchers_count': 3,
            'language': 'Python',
            'watchers': 3,
        }

    def _body_not_found(self):
        return {
            'message': 'Not Found',
            'documentation_url': 'https://developer.github.com/v3'
        }
