"""Preserve original regional replay inputs; no meteorological acquisition."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import zipfile

from archive_store import GDriveStore, check_quota
from alp_radiation_preserve import download_original
import regional_grid_prospective_preserve as prospective

# Exact GitHub artifact API metadata, 19 Dec 2026. Expiry is informational.
PINS = {
    17311445270: (50491080172, 38937, "b0b32cc484506dba0de4fad5fac9416c87be1579cf53b4318c88481f86eb453a", "regional-terrain-solar", "2027-01-02"),
    17311745643: (50491855240, 354387, "2afc15e54e8a1dac236ae9e92e8d99a88d0fdb24dc977b75bc6ad00f54256acb", "regional-terrain-snowpack", "2027-01-02"),
    17309000657: (50484901977, 466212, "28f1dabbb19d3dd0af8a8620e85911e1a42505b4b657dc87ef68c193f7db6293", "regional-phase-evidence", "2027-01-02"),
    17311811863: (50492746959, 636742, "904111e6718e489776fe162b8a09f7276198a49a5dc5cddc739c320cf4871958", "regional-wind-evidence", "2027-01-02"),
    17306728590: (50481284708, 924842, "1e4e7f846e28e60b88de574f17823340163fdc53af696fb81a7b4576c117de6b", "regional-slr-evidence", "2027-01-02"),
    17310649649: (50492341656, 1190846, "4f202b385264d32927e8e9e16018e5d8b8635d01d085e9b26139b9eeb84f18c0", "regional-albedo-evidence", "2027-01-02"),
    17303537525: (50472376816, 79776509, "3c3cee6401fe9faebcf15936b105eb80afaff16764d49ddf8af8307eca851483", "regional-grid-5d-evidence", "2027-01-02"),
    17304595845: (50473643489, 209887517, "40aa188693c5b21b05f0fff729c7ec56a269ee747e317ee934994bd9dc850105", "regional-ensemble-evidence", "2027-01-02"),
    17312987602: (50495825315, 63092, "ac1866f871b0b1f84af2219865d546dd454a84faac740a9ae21dcbd7ae0d389a", "regional-sma-evidence", "2027-01-18"),
    17312218350: (50494751838, 361290, "63fafb852776e806a07833648b89d890cc5138cf2156704649419c98d77c6815", "regional-mf-nivo", "2027-01-18"),
    17319900323: (50512224019, 1767, "64f5da0741d39889e6b60f435092a2ee0debcc4ad733945096f72ce29dc1a904", "regional-masella-artificial-pack", "2027-03-19"),
    17319346905: (50511768882, 2484, "9f5aea212e841f0d490f75bab68445b625280d8a91502168a65bbc2277468f17", "regional-native-conflict", "2027-03-19"),
    17314292965: (50499983347, 3085, "5942f1f3d07ab054f4824b65bccd927e1f968716585f0732a3d1984b8ecf6575", "regional-sma-verification-plan", "2027-03-19"),
    17320050663: (50512710684, 5215, "6dd0fa66de96b48d185fa417f4e500647c7174cd7c9e121dac8312cff21fa1a9", "regional-masella-combined-pack", "2027-03-19"),
    17313139458: (50498433224, 5399, "170dd031701dfbeb6c6e8d9f199f1fd5f8635ac3b9db2deb5e5d0a244ef71f27", "regional-sma-terrain", "2027-03-19"),
    17315576745: (50502947111, 8763, "b13bde0dc00687eb1c0b6fff3d767b587805458d26697aa7b0ee98ae164c182d", "regional-sma-campaign", "2027-03-19"),
    17317140939: (50506134272, 8830, "4227d052e567b850ade8a2d4c3279dd1ae7d78a0d7e9de9335355c3e7b9f8d66", "regional-sx-angular", "2027-03-19"),
    17319580494: (50511513143, 10244, "cdc3035fb8a6c268b1378888681f70301367c0c4881f7f7f1f750759d3e927a1", "regional-masella-hydraulic", "2027-03-19"),
    17318224920: (50510957197, 24487, "8cf3309833754674aeca71894a75ff8702a3a06dfb42ed243a3e4659c422ccaf", "regional-masella-native", "2027-03-19"),
    17319452833: (50512439854, 29043, "292b302ec5b6ee06be752b03ccdf3c0c2f1be6966fda902fedc69d98b8e06182", "regional-masella-unique-node", "2027-03-19"),
    17313841840: (50497903654, 34139, "8b0cc28e034f3d703f6873791b6043791f324f6c7f6233d764c14d319ecd1997", "regional-sma-stations", "2027-03-19"),
    17313569054: (50497583891, 47230, "8d32bcc6a4bbbe94f6a538734babcd4ad2e47f26181c16e8f82d9eaeb4a2c0c9", "regional-sma-06utc", "2027-03-19"),
    17319336152: (50511200215, 111298, "b9404bde3a456b1ce45c811ea25c5bcfc20318e9c2db12c6b9c5c241eef7b45c", "regional-masella-per-asset", "2027-03-19"),
    17315652998: (50503948525, 193698, "6fa01d4b5b1fd268367b333fc64e57318b91a2e8112a497cc399b2e4fdbbff41", "regional-gefs-vertical", "2027-03-19"),
    17316547720: (50504895851, 285812, "80b1aac8d437f557248d55e3554f22111c8cc621499aa7d6bb4a59821e1e2446", "regional-snowmaking-wind", "2027-03-19"),
    17316159319: (50505763745, 297103, "91730846ef4cf1c83159be128aee0cda6315fdd5e99ea542ee2ea938f056518e", "regional-directional-sx", "2027-03-19"),
    17313155520: (50495417684, 2192417, "db8af2871fc374d21252711429a78f6b97221e2e9cde78a83137de3d4d5ae3d2", "regional-prospective-evidence", "2027-03-19"),
}
RESERVE = 1_000_000_000
MAX_EXPANDED = 4 * 1024**3


def path_for(aid):
    run, _, sha, _, _ = PINS[aid]
    namespace = "prospective" if aid == prospective.ARTIFACT else "replay-originals"
    return f"regional/{namespace}/{run}/{aid}-{sha}.zip"


def verify(aid, raw):
    _, size, sha, _, _ = PINS[aid]
    if len(raw) != size or hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError("original ZIP digest or size mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        entries = z.infolist()
        names = [e.filename for e in entries]
        if (len(names) != len(set(names)) or any(
                PurePosixPath(n).is_absolute() or ".." in PurePosixPath(n).parts
                or "\\" in n for n in names)
                or sum(e.file_size for e in entries) > MAX_EXPANDED
                or z.testzip() is not None):
            raise ValueError("invalid or oversized ZIP")
    if aid == prospective.ARTIFACT:
        prospective.verify_zip(raw)


def checked_existing(store, aid):
    _, size, sha, _, _ = PINS[aid]
    rel = path_for(aid)
    meta = store.stat(rel)
    if meta is None:
        return None
    if meta["size"] != size or meta["sha256"] != sha:
        raise ValueError("existing archive metadata mismatch")
    raw = store.get(rel)
    verify(aid, raw)
    return raw


def preserve_one(store, aid, download=download_original):
    run, size, sha, name, expires = PINS[aid]
    rel = path_for(aid)
    if checked_existing(store, aid) is not None:
        status = "verified_existing"
    else:
        if check_quota(store.quota(), size + RESERVE) is not True:
            raise RuntimeError("insufficient or unknown quota")
        raw = download(aid)
        verify(aid, raw)
        status = store.put(rel, raw)
        if checked_existing(store, aid) != raw:
            raise RuntimeError("independent readback differs")
    return {"artifact_id": aid, "run_id": run, "name": name, "bytes": size,
            "sha256": sha, "path": rel, "expires": expires, "status": status,
            "readback_verified": True, "backend": store.name}


def restore(store, aid, target):
    raw = checked_existing(store, aid)
    if raw is None:
        raise FileNotFoundError("private original missing")
    with target.open("xb") as f:
        f.write(raw)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--restore", type=int, choices=PINS)
    p.add_argument("--out", type=Path)
    p.add_argument("--preserve", action="store_true")
    args = p.parse_args()
    if args.preserve == (args.restore is not None) or (args.restore is None) != (args.out is None):
        p.error("choose preserve or restore with out")
    if (os.environ.get("GITHUB_REPOSITORY") != "bionic0x/meteoportinatx"
            or os.environ.get("GITHUB_REF") != "refs/heads/main"
            or os.environ.get("GITHUB_EVENT_NAME") not in ("push", "workflow_dispatch")):
        raise PermissionError("trusted main only")
    store = GDriveStore()
    if args.preserve:
        for aid in PINS:
            print(json.dumps(preserve_one(store, aid)), flush=True)
    else:
        restore(store, args.restore, args.out)


if __name__ == "__main__":
    main()
