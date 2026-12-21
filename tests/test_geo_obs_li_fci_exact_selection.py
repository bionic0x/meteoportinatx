"""Offline exact product identity selection; no provider credentials."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import li_fci_exact_selection as exact


def ident(end, repeat):
    start=end-timedelta(seconds=560)
    def fmt(t):
        return t.strftime('%Y%m%d%H%M%S')
    return ('W_XX-EUMETSAT-Darmstadt,IMG+SAT,MTI1+FCI-1C-RRAD-FDHSI-FD--x-x---x_C_EUMT_'
            f'{fmt(end)}_IDPFI_OPE_{fmt(start)}_{fmt(end)}_N__O_{repeat:04d}_0000')


class ExactSelection(unittest.TestCase):
    def setUp(self):
        self.end=datetime(2026,1,1,12,tzinfo=timezone.utc)
        self.now=self.end+timedelta(days=1)
        self.ends=[self.end,self.end+timedelta(seconds=600)]
        self.names=[ident(t,i) for i,t in enumerate(self.ends)]
        self.rows=[Mock(sensing_end=t) for t in self.ends]
        for row,name in zip(self.rows,self.names):
            row.__str__=Mock(return_value=name)
        self.collection=Mock()
        self.collection.search.return_value=list(reversed(self.rows))

    def test_exact_order_and_bounded_query(self):
        self.assertEqual(exact.select(self.collection,self.names,self.now),self.rows)
        self.collection.search.assert_called_once_with(dtstart=self.end-timedelta(seconds=590),
            dtend=self.ends[1]+timedelta(seconds=30))

    def test_missing_exact_identity_never_substituted(self):
        self.collection.search.return_value=[self.rows[0],Mock(sensing_end=self.ends[1])]
        with self.assertRaises(ValueError):
            exact.select(self.collection,self.names,self.now)

    def test_duplicate_identity_refused(self):
        self.collection.search.return_value=self.rows+[self.rows[0]]
        with self.assertRaises(ValueError):
            exact.select(self.collection,self.names,self.now)

    def test_metadata_mismatch_refused(self):
        self.rows[1].sensing_end=self.ends[1]+timedelta(seconds=1)
        with self.assertRaises(ValueError):
            exact.select(self.collection,self.names,self.now)

    def test_naive_provider_metadata_interpreted_as_utc(self):
        self.rows[0].sensing_end=self.end.replace(tzinfo=None)
        self.assertEqual(exact.select(self.collection,self.names,self.now),self.rows)

    def test_bound_and_no_unbounded_iteration(self):
        self.collection.search.return_value=iter(self.rows+[Mock() for _ in range(50)])
        with self.assertRaises(ValueError):
            exact.select(self.collection,self.names,self.now)
        self.assertIsNotNone(next(self.collection.search.return_value))

    def test_invalid_requests_rejected_before_provider(self):
        for names,now in [(self.names[::-1],self.now),(self.names[:1],self.now),
                          ([self.names[0],self.names[0]],self.now),
                          ([self.names[0],ident(self.ends[1]+timedelta(minutes=10),3)],self.now),
                          (self.names,self.end),(['https://example.invalid/x',self.names[1]],self.now)]:
            with self.subTest(names=names):
                with self.assertRaises(ValueError):
                    exact.select(self.collection,names,now)
        self.collection.search.assert_not_called()


if __name__=='__main__':
    unittest.main()
