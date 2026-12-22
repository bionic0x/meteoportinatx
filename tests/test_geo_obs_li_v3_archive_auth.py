import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import li_v3_archive_auth as a


class ExistingArchiveAuth(unittest.TestCase):
    def setUp(self):
        self.store=Mock()
        self.store._auth.return_value={'Authorization':'Bearer synthetic'}
        self.session=MagicMock()
        self.response=Mock(status_code=200)
        self.response.json.return_value=dict(id='private-folder',mimeType='application/vnd.google-apps.folder',
            trashed=False,capabilities=dict(canAddChildren=True,canListChildren=True))
        self.session.request.return_value=self.response
        self.factory=Mock(return_value=self.store)
        self.sessions=MagicMock()
        self.sessions.return_value.__enter__.return_value=self.session
        self.env={'GDRIVE_FOLDER_ID':'private-folder'}

    def test_existing_refresh_and_folder_get(self):
        r=a.run_probe(self.env,self.factory,self.sessions)
        self.assertEqual(r['state'],'ARCHIVE_OAUTH_REFRESH_AND_FOLDER_VERIFIED')
        self.assertTrue(r['refresh_verified'])
        self.assertFalse(r['direct_write_verified'])
        self.assertEqual(r['visibility'],'APP_VISIBLE_ONLY')
        self.assertNotIn('destination_id',r)
        self.assertNotIn('synthetic',str(r))
        self.store._auth.assert_called_once()
        self.session.request.assert_called_once()
        self.assertEqual(self.session.request.call_args.args[0],'GET')
        self.assertFalse(self.session.request.call_args.kwargs['allow_redirects'])

    def test_no_root(self):
        with self.assertRaises(ValueError):
            a.run_probe({},self.factory,self.sessions)
        self.factory.assert_not_called()

    def test_invalid_folder(self):
        self.response.json.return_value['id']='other'
        with self.assertRaises(ValueError):
            a.run_probe(self.env,self.factory,self.sessions)

    def test_refresh_failure(self):
        self.store._auth.side_effect=PermissionError('synthetic')
        with self.assertRaises(PermissionError):
            a.run_probe(self.env,self.factory,self.sessions)
        self.session.request.assert_not_called()

    def test_write_and_foreign_host_rejected(self):
        t=a.ArchiveReadSession(self.store,self.session)
        for method,url in [('POST',a.API+'/files'),('GET','https://example.invalid/drive/v3/files')]:
            with self.assertRaises(ValueError):
                t.request(method,url)
        self.store._auth.assert_not_called()

    def test_redirect_rejected(self):
        self.response.status_code=302
        with self.assertRaises(ValueError):
            a.run_probe(self.env,self.factory,self.sessions)
        self.response.close.assert_called_once()


if __name__=='__main__':
    unittest.main()
