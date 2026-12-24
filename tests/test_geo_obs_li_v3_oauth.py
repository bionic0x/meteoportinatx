import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import li_v3_oauth as oauth


@unittest.skipUnless(os.name=='posix','POSIX owner-only credential storage')
class OAuthBootstrap(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        self.client=self.root/'client.json'
        self.out=self.root/'adc.json'
        self.client.write_text(json.dumps(dict(installed=dict(auth_uri=oauth.AUTH_URIS[0],
            token_uri=oauth.TOKEN_URI,client_id='test-client',client_secret='test-secret'))))
        self.client.chmod(0o600)
        self.creds=Mock(refresh_token='synthetic-refresh',client_id='test-client',
                        client_secret='test-secret',granted_scopes=[oauth.DRIVE_SCOPE])
        self.flow=Mock()
        self.flow.run_local_server.return_value=self.creds
        self.factory=Mock(return_value=self.flow)
        self.sessions=MagicMock()
        self.probe=Mock(return_value=dict(oauth_folder_read_verified=True,
            can_add_children_reported=True,can_list_children_reported=True))

    def bootstrap(self):
        return oauth.bootstrap(self.client,self.out,'folder',self.factory,Mock(),self.sessions,self.probe)

    def test_refresh_and_get_before_private_publication(self):
        r=self.bootstrap()
        self.assertEqual(r['state'],'OAUTH_REFRESH_AND_FOLDER_VERIFIED')
        self.assertFalse(r['direct_write_verified'])
        self.creds.refresh.assert_called_once()
        self.probe.assert_called_once()
        self.assertEqual(self.out.stat().st_mode & 0o777,0o600)
        data=oauth.read_private(self.out)
        self.assertEqual(data['type'],'authorized_user')
        self.assertNotIn('token',data)
        self.assertNotIn('refresh_token',r)
        self.assertTrue(self.factory.call_args.kwargs['autogenerate_code_verifier'])
        self.assertEqual(self.flow.run_local_server.call_args.kwargs['host'],'127.0.0.1')

    def test_existing_credentials_untouched(self):
        oauth.publish_private(self.out,{'old':True})
        with self.assertRaises(ValueError):
            self.bootstrap()
        self.assertEqual(oauth.read_private(self.out),{'old':True})
        self.factory.assert_not_called()

    def test_refresh_failure_does_not_publish(self):
        self.creds.refresh.side_effect=RuntimeError('synthetic')
        with self.assertRaises(RuntimeError):
            self.bootstrap()
        self.assertFalse(self.out.exists())
        self.probe.assert_not_called()

    def test_no_refresh_token(self):
        self.creds.refresh_token=None
        with self.assertRaises(ValueError):
            self.bootstrap()
        self.assertFalse(self.out.exists())

    def test_destination_denied(self):
        self.probe.return_value['can_add_children_reported']=False
        with self.assertRaises(ValueError):
            self.bootstrap()
        self.assertFalse(self.out.exists())

    def test_insecure_input_rejected(self):
        self.client.chmod(0o644)
        with self.assertRaises(ValueError):
            self.bootstrap()
        self.factory.assert_not_called()

    def test_symlink_refused(self):
        self.out.symlink_to(self.client)
        with self.assertRaises(ValueError):
            self.bootstrap()
        self.factory.assert_not_called()

    def test_wrong_oauth_endpoint_refused(self):
        d=oauth.read_private(self.client)
        d['installed']['token_uri']='https://example.invalid/token'
        self.client.write_text(json.dumps(d))
        with self.assertRaises(ValueError):
            self.bootstrap()
        self.factory.assert_not_called()

    def test_explicit_user_scope_required(self):
        self.bootstrap()
        data=oauth.read_private(self.out)
        data['scopes']=[]
        with self.assertRaises(ValueError):
            oauth.authorized_user(data)


if __name__=='__main__':
    unittest.main()
