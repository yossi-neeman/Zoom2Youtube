#!/usr/bin/env python3
"""
Tests for ZoomRecordingDownloader.delete_recording (moving a cloud recording to Zoom's trash)
"""

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).parent.parent))

from zoom_downloader import ZoomApiError, ZoomRecordingDownloader


def _response(status, body=None):
    resp = Mock()
    resp.status_code = status
    resp.text = '' if body is None else str(body)
    resp.json.return_value = body if isinstance(body, dict) else {}
    return resp


class TestDeleteRecording(unittest.TestCase):

    def setUp(self):
        self.zoom = ZoomRecordingDownloader('account', 'client', 'secret')
        self.zoom.access_token = 'token'
        patcher = patch('zoom_downloader.requests.delete', return_value=_response(204))
        self.delete = patcher.start()
        self.addCleanup(patcher.stop)

    def test_moves_the_recording_to_the_trash(self):
        self.zoom.delete_recording('abc123==')

        (url,), kwargs = self.delete.call_args
        self.assertEqual(url, 'https://api.zoom.us/v2/meetings/abc123%3D%3D/recordings')
        self.assertEqual(kwargs['params'], {'action': 'trash'})
        self.assertEqual(kwargs['headers']['Authorization'], 'Bearer token')
        self.assertIn('timeout', kwargs)

    def test_uuid_with_a_slash_is_double_encoded(self):
        # Zoom requires double URL-encoding for UUIDs that start with / or contain //
        self.zoom.delete_recording('/ab//cd==')
        (url,), _ = self.delete.call_args
        self.assertEqual(url, 'https://api.zoom.us/v2/meetings/%252Fab%252F%252Fcd%253D%253D/recordings')

    def test_fetches_a_token_first_when_there_is_none(self):
        self.zoom.access_token = None
        with patch.object(self.zoom, 'get_access_token',
                          side_effect=lambda: setattr(self.zoom, 'access_token', 'fresh')) as get_token:
            self.zoom.delete_recording('abc')
        get_token.assert_called_once()
        self.assertEqual(self.delete.call_args[1]['headers']['Authorization'], 'Bearer fresh')

    def test_missing_scope_says_which_permission_to_add(self):
        self.delete.return_value = _response(400, {
            'code': 4711,
            'message': 'Invalid access token, does not contain scopes:[cloud_recording:delete:meeting_recording]',
        })
        with self.assertRaises(ZoomApiError) as ctx:
            self.zoom.delete_recording('abc')
        self.assertEqual(ctx.exception.status, 403)
        self.assertIn('not allowed to delete recordings', str(ctx.exception))
        self.assertIn('cloud_recording:delete:meeting_recording', str(ctx.exception))

    def test_no_permission_answer_is_a_permission_error(self):
        # Zoom's other way of saying the app or user may not delete recordings
        self.delete.return_value = _response(400, {'code': 200, 'message': 'No permission.'})
        with self.assertRaises(ZoomApiError) as ctx:
            self.zoom.delete_recording('abc')
        self.assertEqual(ctx.exception.status, 403)
        self.assertIn('not allowed to delete recordings', str(ctx.exception))

    def test_recording_zoom_does_not_know_is_not_found(self):
        self.delete.return_value = _response(404, {'code': 3301, 'message': 'There is no recording for this meeting.'})
        with self.assertRaises(ZoomApiError) as ctx:
            self.zoom.delete_recording('abc')
        self.assertEqual(ctx.exception.status, 404)

    def test_other_zoom_failure_carries_zooms_message(self):
        self.delete.return_value = _response(500, {'code': 1, 'message': 'Zoom is having a bad day'})
        with self.assertRaises(ZoomApiError) as ctx:
            self.zoom.delete_recording('abc')
        self.assertEqual(ctx.exception.status, 502)
        self.assertIn('Zoom is having a bad day', str(ctx.exception))

    def test_empty_uuid_is_rejected_without_calling_zoom(self):
        with self.assertRaises(ValueError):
            self.zoom.delete_recording('')
        self.delete.assert_not_called()


if __name__ == '__main__':
    unittest.main()
