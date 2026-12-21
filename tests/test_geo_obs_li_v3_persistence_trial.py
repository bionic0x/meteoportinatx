import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import li_v3_persistence_trial as t


class Trial(unittest.TestCase):
    def setUp(self):
        self.session=Mock()
        self.drive=t.NewNamespace(self.session,'root',t.trial_name('123'))
        self.store=Mock()
        self.store._auth.return_value={'Authorization':'Bearer synthetic'}

    def test_exact_numeric_run(self):
        self.assertEqual(t.trial_name('123'),'li-v3-validation-123')
        for bad in ('../x','', '1/2'):
            with self.assertRaises(ValueError):
                t.trial_name(bad)
        self.assertEqual(t.canary('123'),t.canary('123'))
        self.assertNotEqual(t.canary('123'),t.canary('124'))

    def test_refuse_existing_namespace(self):
        with patch.object(self.drive,'find',return_value={'id':'existing'}):
            with self.assertRaises(ValueError):
                self.drive.make_folder('root',self.drive.name)
        self.session.request.assert_not_called()

    def test_refuse_other_root_and_names(self):
        with self.assertRaises(ValueError):
            self.drive.make_folder('other',self.drive.name)
        self.drive.namespace='new'
        with self.assertRaises(ValueError):
            self.drive.make_folder('root','capture-'+'a'*32)
        with self.assertRaises(ValueError):
            self.drive.upload('root','canary.json',b'x','application/json')
        with self.assertRaises(ValueError):
            self.drive.upload('new','other.json',b'x','application/json')

    def test_create_transport_refuses_update_and_external(self):
        s=t.CreateSession(self.store,self.session)
        for method,url in [('PATCH',t.v3.API+'/files/x'),('POST','https://example.invalid/files'),
                           ('DELETE',t.v3.API+'/files/x')]:
            with self.assertRaises(ValueError):
                s.request(method,url)
        self.store._auth.assert_not_called()

    def test_post_redirect_refused(self):
        self.session.request.return_value.status_code=302
        s=t.CreateSession(self.store,self.session)
        with self.assertRaises(ValueError):
            s.request('POST',t.v3.API+'/files',json={})
        self.assertFalse(self.session.request.call_args.kwargs['allow_redirects'])

    def test_existing_canary_not_replaced(self):
        self.drive.namespace='new'
        with patch.object(self.drive,'find',return_value={'id':'existing'}):
            with self.assertRaises(ValueError):
                self.drive.upload('new','canary.json',b'x','application/json')
        self.session.request.assert_not_called()

    def test_no_visible_source_not_zero_lightning(self):
        d=Mock()
        d.request.return_value.json.return_value={'files':[]}
        self.assertEqual(t.select_source(d,'root',Path('/unused'),Mock()),
                         (None,0,'NO_VISIBLE_CAPTURE'))

    def test_restore_canary_only_is_not_real_capture(self):
        d=Mock()
        d.read.return_value=t.canonical(dict(schema=t.SCHEMA,run_id='123',source=None))
        archive=Mock()
        archive.strict_json.side_effect=__import__('json').loads
        with patch.object(t,'verified_child',return_value='visible'),patch.object(t.v3,'verify_remote'):
            report=t.restore_trial(d,'root','123',archive)
        self.assertTrue(report['synthetic_canary_restore_verified'])
        self.assertFalse(report['real_capture_restore_verified'])
        self.assertFalse(report['recurring_restore_verified'])
        d.upload.assert_not_called()


if __name__=='__main__':
    unittest.main()
