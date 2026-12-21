"""Read-only validation of explicit local reader against previously archived scene."""
import json
import os
from pathlib import Path
import sys
import tempfile
import numpy as np

import li_fci_crop as crop
import li_fci_native as native
import li_fci_halo as halo
import li_fci_local_reader as local
import li_fci_halo_select as selector
import li_drive_reconcile_v3 as v3
import li_v3_persistence_trial as trial
from archive_store import GDriveStore
from li_v3_archive_auth import ArchiveReadSession, archive_root


def verify(drive,root,archive):
    run_id='50828230941'
    print('FCI_DIAGNOSTIC_SOURCE',flush=True)
    folder=trial.verified_child(drive,root,native.namespace(run_id),True)
    raw=drive.read(trial.verified_child(drive,folder,'crop.npz'),crop.MAX_CROP)
    doc=archive.strict_json(drive.read(trial.verified_child(drive,folder,'receipt.json'),trial.CAP))
    rows=native.validate(doc,raw,run_id,archive)
    with tempfile.TemporaryDirectory(prefix='private-fci-local-reader-') as tmp:
        paths=[]
        for i,row in enumerate(rows):
            print('FCI_DIAGNOSTIC_STRIP',i,flush=True)
            data=drive.read(trial.verified_child(drive,folder,row['object']),native.MAX_CHUNK)
            native.check(data,row)
            path=Path(tmp)/row['basename']
            path.write_bytes(data)
            paths.append(str(path))
            header=local.strip(path)
            print('FCI_DIAGNOSTIC_NATIVE_GEOMETRY',i,header.width,header.height,flush=True)
            old=crop.source.read([str(path)])['ir_105'].attrs['area']
            print('FCI_DIAGNOSTIC_EXTENT_MAX_DELTA_M',float(np.max(np.abs(np.asarray(header.area_extent)-np.asarray(old.area_extent)))),flush=True)
            v3.require(header.width==old.width and header.height==old.height and
                       selector.compatible(header,old) and
                       np.allclose(header.area_extent,old.area_extent,rtol=0,atol=.02),
                       'metadata vs Satpy strip geometry')
            v3.require(crop.source.bounds(header,(-1.6,36.7,4.6,42.7))==
                       crop.source.bounds(old,(-1.6,36.7,4.6,42.7)),'projected integer bounds differ')
        # Existing scene has known missing coastal margin. Do not demand
        # a full halo on a deliberately incomplete historical input.
        print('FCI_DIAGNOSTIC_ASSEMBLE',flush=True)
        scene=local.read(paths)
        native.exact_arrays(raw,crop.arrays_from_scene(scene))
        new=halo.extract(scene)
        old_scene=crop.source.read(paths)
        old=halo.extract(old_scene)
        v3.require(set(new)==set(old) and
                   all(np.array_equal(new[k],old[k],equal_nan=True) for k in new),
                   'local halo pixel mismatch')
        # Repeat local decode on identical paths to exercise file lifetime.
        print('FCI_DIAGNOSTIC_REPEAT',flush=True)
        native.exact_arrays(raw,crop.arrays_from_scene(local.read(paths)))
        return dict(state='FCI_LOCAL_READER_EXACT_REPLAY_PASS',
                    native_strips=len(paths),complete_regions=sum(r['state']=='NATIVE_HALO_COMPLETE'
                    for r in halo.summarize(new).values()),
                    repeated_decode_verified=True,operational=False)


def main():
    try:
        from requests import Session
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
        import geo_obs_li_archive as archive
        root=archive_root(os.environ)
        with Session() as session:
            result=verify(v3.Drive(ArchiveReadSession(GDriveStore(),session)),root,archive)
    except Exception as exc:
        result=dict(state='UNKNOWN',error_type=type(exc).__name__,operational=False)
    print(json.dumps(result,indent=2,allow_nan=False))
    return 2 if result['state']=='UNKNOWN' else 0


if __name__=='__main__':
    raise SystemExit(main())
