import datetime as dt
import unittest
from unittest.mock import Mock, patch

import vanboards


class VancouverDirectory(unittest.TestCase):
    @patch('vanboards.Path.write_text')
    def test_independent_markets(self, write):
        now = dt.datetime(2026, 12, 30)
        directory = {'/company/sample': 'Sample'}
        state = {'directory': now.isoformat(), 'next': 14}
        get = Mock(return_value=Mock(content=b"""
            <a href="/company/sample/">Sample</a>
            <a href="/company/sample/jobs">Jobs</a>
            <a href="https://other.example/company/other">Other</a>
        """))
        vanboards.discover(get, now, directory, state)
        self.assertEqual(directory, {'/company/sample': 'Sample',
                                     'https://builtinvancouver.org/company/sample': 'Sample'})
        self.assertEqual(state['next'], 14)
        self.assertEqual(state['vancouver_next'], 6)
        vanboards.discover(get, now, directory, state)
        self.assertEqual(get.call_count, 5)
        write.assert_called_once()

    @patch('vanboards.Path.write_text')
    def test_outage_preserves_cache(self, write):
        directory = {'https://builtinvancouver.org/company/sample': 'Sample'}
        state = {'vancouver_next': 6}
        vanboards.discover(Mock(return_value=Mock(content=b'<html></html>')), dt.datetime(2026, 12, 30), directory, state)
        self.assertEqual(state, {'vancouver_next': 6})
        self.assertEqual(len(directory), 1)
        write.assert_not_called()
