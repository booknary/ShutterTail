import unittest
from unittest.mock import patch

from desktop_app import Bridge
from desktop_backend import DesktopBackend


class DesktopDetailsTests(unittest.TestCase):
    def test_no_place_endpoint_and_clipboard_validation_without_network(self):
        backend = DesktopBackend()
        self.addCleanup(backend.close)
        bridge = Bridge(backend)
        with patch('requests.Session.request', side_effect=AssertionError('No network')) as request:
            self.assertFalse(bridge.call('map_place', {'id':'test'})['ok'])
            for value in ('', None, 'a'*32001):
                self.assertFalse(bridge.call('clipboard', {'text':value})['ok'])
            request.assert_not_called()
