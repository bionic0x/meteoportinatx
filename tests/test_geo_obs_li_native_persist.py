import hashlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import li_v3_native_persist as n


class Product:
    def __init__(self,name,data):
        self.name,self.data=name,data
    def __str__(self):
        return self.name
    def open(self):
        return io.BytesIO(self.data)


class NativeTransport(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.cat=self.root/'cat'
        self.cat.write_bytes(b'catalogue')
        self.native=self.root/'native'
        self.native.mkdir()
        self.seq=Mock(MAX_ZIP=100)
        self.seq.catalogue.return_value=dict(query_start='2026-12-20T12:00:00+00:00',
            query_end='2026-12-20T13:00:00+00:00',
            products=[dict(product='p',md5=hashlib.md5(b'original').hexdigest())])
        self.collection=Mock()
        self.collection.search.return_value=[Product('p',b'original')]

    def test_exact_native_bytes(self):
        self.assertEqual(n.fetch_native(self.cat,self.native,self.collection,self.seq),0)
        self.assertEqual((self.native/'p.zip').read_bytes(),b'original')

    def test_wrong_md5_never_published(self):
        self.collection.search.return_value=[Product('p',b'wrong')]
        with self.assertRaises(ValueError):
            n.fetch_native(self.cat,self.native,self.collection,self.seq)
        self.assertFalse((self.native/'p.zip').exists())

    def test_duplicate_provider_identity_rejected(self):
        self.collection.search.return_value*=2
        with self.assertRaises(ValueError):
            n.fetch_native(self.cat,self.native,self.collection,self.seq)

    def test_missing_product_rejected(self):
        self.collection.search.return_value=[]
        with self.assertRaises(ValueError):
            n.fetch_native(self.cat,self.native,self.collection,self.seq)

    def test_stream_cap(self):
        self.seq.MAX_ZIP=2
        with self.assertRaises(ValueError):
            n.fetch_native(self.cat,self.native,self.collection,self.seq)
        self.assertFalse((self.native/'p.zip').exists())

    def test_existing_bytes_not_replaced(self):
        (self.native/'p.zip').write_bytes(b'preserved')
        with self.assertRaises(ValueError):
            n.fetch_native(self.cat,self.native,self.collection,self.seq)
        self.assertEqual((self.native/'p.zip').read_bytes(),b'preserved')


if __name__=='__main__':
    unittest.main()
