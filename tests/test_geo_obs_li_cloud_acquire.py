"""No real provider authentication or downloads in PR CI."""
import hashlib
import io
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'scripts'),
              str(Path(__file__).resolve().parents[1]/'src')]
import li_cloud_acquire as c

NOW=datetime(2026,12,21,10,20,tzinfo=timezone.utc)
START=datetime(2026,12,19,12,tzinfo=timezone.utc)


class CloudAcquire(unittest.TestCase):
    def fixture(self,root,raw):
        cat=root/'catalogue';cat.write_bytes(b'fixture')
        native=root/'native';native.mkdir()
        plan={'products':[dict(product='synthetic',md5=hashlib.md5(raw).hexdigest())]}
        store=Mock()
        store.get_product.return_value.open.side_effect=lambda:io.BytesIO(raw)
        return cat,native,plan,store

    def test_preview_no_auth_or_network(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with patch.object(c,'provider',side_effect=AssertionError('unexpected auth')):
                result=c.run(root,START,NOW)
            self.assertEqual(result['state'],'PREVIEW_ONLY')
            self.assertEqual(list(root.iterdir()),[])

    def test_missing_credentials_no_token(self):
        with patch.object(c,'version',return_value='4.0.0'):
            with self.assertRaises(ValueError):
                c.provider({})

    def test_bounded_stream_and_idempotent_native(self):
        with tempfile.TemporaryDirectory() as d:
            cat,native,plan,store=self.fixture(Path(d),b'synthetic bytes')
            with patch.object(c,'catalogue',return_value=plan):
                self.assertEqual(c.acquire(cat,native,store),0)
                self.assertEqual(c.acquire(cat,native,store),0)
            store.get_product.assert_called_once_with(collection_id=c.COLLECTION,product_id='synthetic')
            self.assertEqual((native/'synthetic.zip').read_bytes(),b'synthetic bytes')

    def test_checksum_and_size_fail_before_publication(self):
        with tempfile.TemporaryDirectory() as d:
            cat,native,plan,store=self.fixture(Path(d),b'0123456789')
            with patch.object(c,'catalogue',return_value=plan),patch.object(c,'MAX_ZIP',5):
                with self.assertRaises(ValueError):c.acquire(cat,native,store)
            self.assertEqual(list(native.iterdir()),[])
            plan['products'][0]['md5']='0'*32
            with patch.object(c,'catalogue',return_value=plan):
                with self.assertRaises(ValueError):c.acquire(cat,native,store)
            self.assertEqual(list(native.iterdir()),[])

    def test_existing_conflict_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            cat,native,plan,store=self.fixture(Path(d),b'correct')
            f=native/'synthetic.zip';f.write_bytes(b'previous')
            with patch.object(c,'catalogue',return_value=plan):
                with self.assertRaises(ValueError):c.acquire(cat,native,store)
            self.assertEqual(f.read_bytes(),b'previous')
            store.get_product.assert_not_called()

    def test_stream_deadline(self):
        with tempfile.TemporaryDirectory() as d:
            cat,native,plan,store=self.fixture(Path(d),b'data')
            with patch.object(c,'catalogue',return_value=plan):
                with self.assertRaises(ValueError):c.acquire(cat,native,store,clock=iter([0,181]).__next__)
            self.assertEqual(list(native.iterdir()),[])

if __name__=='__main__':unittest.main()
