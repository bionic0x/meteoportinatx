"""Owner-local OAuth bootstrap, never copy credentials to archives."""
import argparse
import json
import os
import stat
import tempfile
from pathlib import Path

DRIVE_SCOPE = 'https://www.googleapis.com/auth/drive'
TOKEN_URI = 'https://oauth2.googleapis.com/token'
AUTH_URIS = ('https://accounts.google.com/o/oauth2/auth',
             'https://accounts.google.com/o/oauth2/v2/auth')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def private_path(path):
    path = Path(path).expanduser().absolute()
    parent = path.parent
    info = parent.stat()
    require(parent.resolve()==parent and stat.S_ISDIR(info.st_mode) and
            info.st_uid==os.getuid() and not info.st_mode & 0o077,
            'owner-only real credential directory required')
    require(not any((a/'.git').exists() for a in (parent,*parent.parents)),
            'credentials outside Git checkout')
    return path


def read_private(path):
    path = private_path(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid==os.getuid() and
                not info.st_mode & 0o077 and 0 < info.st_size <= 65536,
                'owner-only regular credential file required')
        data = stream.read(65537)
        require(0 < len(data) <= 65536, 'credential size limit')
    return json.loads(data)


def publish_private(path, data):
    path = private_path(path)
    with tempfile.TemporaryDirectory(prefix='.oauth-', dir=path.parent) as temp:
        staged = Path(temp)/'credentials.json'
        fd = os.open(staged, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(data, stream, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(staged, path)


def authorized_user(data):
    require(data.get('type')=='authorized_user' and data.get('token_uri')==TOKEN_URI,
            'Google authorized user credentials required')
    require(all(isinstance(data.get(k),str) and data[k] for k in
                ('client_id','client_secret','refresh_token')), 'missing OAuth fields')
    require(isinstance(data.get('scopes'),list) and DRIVE_SCOPE in data['scopes'],
            'Drive grant missing')
    return data


def load_credentials(path, scope):
    if path is None:
        import google.auth
        credentials,_ = google.auth.default(scopes=[scope])
        return credentials
    from google.oauth2.credentials import Credentials
    data = authorized_user(read_private(path))
    return Credentials.from_authorized_user_info(data, scopes=[DRIVE_SCOPE])


def bootstrap(client, output, folder_id, make_flow, refresh_request, session_factory, probe):
    output = private_path(output)
    require(not output.exists() and not output.is_symlink(),
            'existing credential file preserved')
    config = read_private(client)
    installed = config.get('installed',{})
    require(isinstance(installed,dict) and installed.get('auth_uri') in AUTH_URIS and
            installed.get('token_uri')==TOKEN_URI and
            all(isinstance(installed.get(k),str) and installed[k]
                for k in ('client_id','client_secret')), 'Google desktop OAuth client required')
    flow = make_flow({'installed':installed}, scopes=[DRIVE_SCOPE],
                     autogenerate_code_verifier=True)
    creds = flow.run_local_server(host='127.0.0.1', port=0, open_browser=True,
                                  timeout_seconds=180, authorization_prompt_message=None,
                                  success_message='Authorization received. Return to Terminal.',
                                  access_type='offline', prompt='consent')
    require(bool(creds.refresh_token), 'offline refresh token missing')
    creds.refresh(refresh_request)
    granted = getattr(creds,'granted_scopes',None)
    require(granted is None or DRIVE_SCOPE in granted, 'Drive grant missing')
    with session_factory(creds) as session:
        report = probe(session, folder_id)
    require(report.get('oauth_folder_read_verified') is True and
            report.get('can_add_children_reported') is True and
            report.get('can_list_children_reported') is True, 'destination not writable/listable')
    data = authorized_user(dict(type='authorized_user',client_id=creds.client_id,
                                client_secret=creds.client_secret,refresh_token=creds.refresh_token,
                                token_uri=TOKEN_URI,scopes=[DRIVE_SCOPE]))
    publish_private(output, data)
    return dict(report,state='OAUTH_REFRESH_AND_FOLDER_VERIFIED',
                refresh_verified=True,credentials_saved_locally=True,
                direct_write_verified=False,recurring_restore_verified=False,operational=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--client-secrets',type=Path,required=True)
    parser.add_argument('--credentials-file',type=Path,required=True)
    parser.add_argument('--folder-id',required=True)
    a=parser.parse_args()
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import AuthorizedSession, Request
        from li_drive_reconcile_v3 import Drive, safe_id
        from li_v3_audit import probe
        safe_id(a.folder_id)
        report=bootstrap(a.client_secrets,a.credentials_file,a.folder_id,
                         InstalledAppFlow.from_client_config,Request(),AuthorizedSession,
                         lambda session, folder: probe(Drive(session),folder))
    except Exception as exc:
        report=dict(state='UNKNOWN',error_type=type(exc).__name__,refresh_verified=False,
                    direct_write_verified=False,recurring_restore_verified=False,operational=False)
    print(json.dumps(report,indent=2,allow_nan=False))
    return 0 if report['state']=='OAUTH_REFRESH_AND_FOLDER_VERIFIED' else 2


if __name__=='__main__':
    raise SystemExit(main())
