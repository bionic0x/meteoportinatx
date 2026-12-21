"""Use the existing MeteoPortinatx drive.file identity, GET only."""
import json
import os
from urllib.parse import urlsplit

from archive_store import GDriveStore
from li_drive_reconcile_v3 import API, Drive, require, safe_id
from li_v3_audit import probe


class ArchiveReadSession:
    """Reuse the existing refresh implementation; no POST to Drive, no redirects."""

    def __init__(self, store, session):
        self.store = store
        self.session = session

    def request(self, method, url, **kwargs):
        u = urlsplit(url)
        require(method=='GET' and u.scheme=='https' and
                u.netloc==urlsplit(API).netloc and
                (u.path=='/drive/v3/files' or u.path.startswith('/drive/v3/files/'))
                and not u.fragment and not u.query, 'restricted archive transport')
        require(not kwargs.get('headers'), 'caller headers not supported')
        response = self.session.request(method,url,headers=self.store._auth(),
                                        allow_redirects=False,**kwargs)
        if 300 <= response.status_code < 400:
            response.close()
            raise ValueError('Drive redirect rejected')
        return response


def archive_root(env):
    return safe_id(env.get('GDRIVE_FOLDER_ID'))


def run_probe(env, store_factory, session_factory):
    folder_id=archive_root(env)
    # A new store has no cached token; its first GET must refresh.
    store=store_factory(env=env)
    with session_factory() as session:
        report=probe(Drive(ArchiveReadSession(store,session)),folder_id)
    report.pop('destination_id',None)
    return dict(report,state='ARCHIVE_OAUTH_REFRESH_AND_FOLDER_VERIFIED',
                refresh_verified=True,credential_source='EXISTING_ARCHIVE_ENV',
                configured_scope='drive.file',visibility='APP_VISIBLE_ONLY',
                direct_write_verified=False,operational=False)


def main():
    try:
        from requests import Session
        report=run_probe(os.environ,GDriveStore,Session)
    except Exception as exc:
        # Never reveal credential values, destination IDs, URLs or response bodies.
        report=dict(state='UNKNOWN',error_type=type(exc).__name__,
                    refresh_verified=False,oauth_folder_read_verified=False,
                    direct_write_verified=False,operational=False)
    print(json.dumps(report,indent=2,allow_nan=False))
    return 0 if report['state']=='ARCHIVE_OAUTH_REFRESH_AND_FOLDER_VERIFIED' else 2


if __name__=='__main__':
    raise SystemExit(main())
