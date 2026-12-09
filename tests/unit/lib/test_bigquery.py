from datetime import datetime
from unittest import TestCase, mock
from gitmostwanted.lib.bigquery import queries
from gitmostwanted.lib.bigquery.job import Job, results_of
from gitmostwanted.lib.bigquery.result import ResultJob


class LibBigQueryResultTestCase(TestCase):
    def setUp(self):
        pass

    def test_convert_incoming_obj(self):
        result = ResultJob(self.response_example())

        self.assertEqual(len(result), 2)
        self.assertEqual(next(result), ['29028775', 'facebook/react-native', '225'])
        self.assertEqual(next(result), ['29028776', 'facebook/react-native2', '226'])
        self.assertRaises(StopIteration, next, result)

    def test_convert_incoming_empty_obj(self):
        result = ResultJob(self.response_example_empty())

        self.assertEqual(len(result), 0)
        self.assertRaises(StopIteration, next, result)

    def test_convert_one_page_of_many(self):
        data = self.response_example()
        data['totalRows'] = '5'
        data['pageToken'] = 'next'
        result = ResultJob(data)

        self.assertEqual(len(list(result)), 2)

    def response_example_empty(self):
        data = self.response_example()
        data['rows'] = []
        data['totalRows'] = 0
        return data

    def response_example(self):
        return {
            'cacheHit': False,
            'jobComplete': True,
            'jobReference': {
                'jobId': 'job_123-4567',
                'projectId': 'my-project-1234567890'
            },
            'kind': 'bigquery#queryResponse',
            'rows': [
                {
                    'f': [
                        {'v': '29028775'},
                        {'v': 'facebook/react-native'},
                        {'v': '225'}
                    ]
                },
                {
                    'f': [
                        {'v': '29028776'},
                        {'v': 'facebook/react-native2'},
                        {'v': '226'}
                    ]
                }
            ],
            'schema': {
                'fields': [
                    {
                        'mode': 'NULLABLE',
                        'name': 'repo_id',
                        'type': 'INTEGER'
                    },
                    {
                        'mode': 'NULLABLE',
                        'name': 'repo_name',
                        'type': 'STRING'
                    },
                    {
                        'mode': 'NULLABLE',
                        'name': 'cnt',
                        'type': 'INTEGER'
                    }
                ]
            },
            'totalBytesProcessed': '5568164',
            'totalRows': '2'
        }


class LibBigQueryQueriesTestCase(TestCase):
    def test_stars_by_repo_monthly(self):
        query = queries.stars_by_repo_monthly(7, datetime(2026, 1, 1), datetime(2026, 4, 1))
        self.assertIn('FROM `githubarchive.month.*`', query)
        self.assertIn("_TABLE_SUFFIX BETWEEN '202601' AND '202604'", query)
        self.assertIn('repo.id = 7', query)
        self.assertIn(queries.SCORE, query)

    def test_most_starred_queries(self):
        day = queries.most_starred_day(datetime(2026, 5, 14))
        self.assertIn('FROM `githubarchive.day.20260514`', day)
        rng = queries.most_starred_range(datetime(2026, 5, 11), datetime(2026, 5, 17))
        self.assertIn("_TABLE_SUFFIX BETWEEN '0260511' AND '0260517'", rng)
        for query in (day, rng):
            self.assertIn(queries.SCORE, query)
            self.assertIn('LIMIT 50', query)


class LibBigQueryJobTestCase(TestCase):
    def test_results_of_waits_for_completion(self):
        job = mock.MagicMock()
        type(job).complete = mock.PropertyMock(side_effect=[False, False, True])
        job.results = ['row']

        self.assertEqual(results_of(job, interval=0), ['row'])

    def test_job_insert_payload(self):
        mock_api = mock.MagicMock()
        mock_api.project_id = 'test-project'
        mock_jobs = mock.MagicMock()
        mock_api.jobs.return_value = mock_jobs
        mock_jobs.insert.return_value.execute.return_value = {
            'jobReference': {'jobId': 'job_123'}
        }

        job = Job(mock_api, 'SELECT 1')
        job_id = job.execute()

        self.assertEqual(job_id, 'job_123')
        mock_jobs.insert.assert_called_once()
        _, kwargs = mock_jobs.insert.call_args
        body = kwargs['body']
        self.assertIn('jobId', body['jobReference'])
        self.assertNotIn('job_id', body['jobReference'])

