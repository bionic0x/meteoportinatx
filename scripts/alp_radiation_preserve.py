"""Preserve an exact radiation probe artifact with independent readback."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile
import zipfile
import json

from archive_store import GDriveStore, check_quota

ARTIFACTS = {
    # H10 P6 conditional phase-volume diagnostic, 4560 unique rows.
    17322437268: (50519132937, 285952, "78086ce1b5defd3f14154c80c2c1039e2a8217b1aa59374ae20395bda562bc27"),
    # First 28-candidate stratified Grandvalira forcing receipt.
    17322475671: (50518615071, 114307, "ca74f9a1602874c46d0d4c6b46d38906ed453e930319db7b268b39107595466e"),
    # Matched pilot directional shadow replay, 10080 candidate-hour records.
    17322497730: (50520392324, 147167, "7b298e5f2be7746562f505ba9ca2e5e056f0225499255200f289d0c43d92d0fb"),
    # H10-P5 144 stability trials and 36 matched neutral controls.
    17321363144: (50517182011, 25955, "c37fad8b2683e2f1a318903cfada4a6a10f2159fec59ea0b11d1b02b3c195ba7"),
    # H10-P4.4 900 SWE-retention trials and 50 matched controls.
    17321746868: (50517952067, 133946, "e1cde24d765963b9cbc04011301a52f6f656afe4c014e5ff797ecb4964ed6d15"),
    # First combined natural and produced snow replay: 90 complete trials.
    17321092601: (50516737275, 12110, "a9f4796af0938b64d9bf1b11054baed258a2d62aab4af731f5beb06df3193978"),
    # First strict PASS receipt: 223 decoded fields, 36 forced trials and two controls.
    17319698668: (50513826949, 27635, "ca0cf6e5b20068d88d850829a525354b6f760e4c8d09517c7b225d80241faca6"),
    # First nine-witness partition receipt from trusted private restore.
    17317375351: (50506220517, 4017, "c240dc5dee8c882195781875d3319d0b1abd63e92f29fa256253bdeba2020b50"),
    # GEO-05 independent 38-trial conditional wet enthalpy replay.
    17318967472: (50510839792, 27805, "d81eee2755e10270da8fb631fe2d31652fb7a65a6d9c05b0e3910dae406aa81a"),
    # First full precipitation snow replay from five private originals (36 + 2 controls).
    17319036687: (50511102022, 27140, "e2040bb9bf17d1b4bcbe74edc18f3824b10a1f49b094d98af298fc6c8dc90d00"),
    # First controlled H10-P4 retention experiment, 180 + 10 complete trials.
    17319069104: (50512686519, 14982, "d1e55101e6d02e619b55c65b60a88146ab5f6c0b6532b1ce0aba257d5d5d5549"),
    # H10-P4.2 matched initial state experiment, 324 + 18 complete trials.
    17320528334: (50515728690, 39163, "01d3e81e5bf5189fbeaee346bc4a905de0f1903a7a2f3c167e0ebf2f126b7e1a"),
    # First trusted-main precipitation partition receipt, 50 fresh GRIB2 decodes.
    17316129519: (50505760789, 1988, "67bc6a89182a758feafc1566145b34dd205daa0c524f5fc2b96e803515efab9a"),
    # Native IFS72 total precipitation and snowfall, 50 exact fields.
    17316176022: (50503205570, 18903670, "35d3ecb83a403bf0e31bf0ace549b56412e38c06e4b8a04c71bc0ef0c83d1162"),
    # First trusted private IFS72 dry/wet replay: complete 24 wet trajectories.
    17316076137: (50503396052, 24832, "051dd3cbaed6ef617f0cdcf6f6b580e97da0fcfe9add5ca81a88eaa4f407de02"),
    # Native IFS72 atmosphere: exact original 125 fields / 25 endpoints.
    17313614425: (50496607198, 66104329, "a44d6fcf2d1cc75d014d0d7ffe79b78ae4cdc4f8fb3f2c8e21934a4f0cf686f3"),
    # RC4 station pilot: exact frozen forecast and observation sources.
    17313290708: (50495946658, 92127, "622fef0e79c65fb56b1129e7e2c320c8e3400b77a3825440ec9218283dad5032"),
    # Native radiation gap recovery originals.
    17311866460: (50491140371, 11309945, "ece8b8c409242b36885d6e70a32a300311d5994c63017e4ba447a350d03bd40b"),
    17309749308: (50490168002, 4728, "d816160fd9d91123154a2d549f98acfabaf92f49369b3aa0368f2e4970655561"),
    17312282626: (50493985142, 10213863, "1ed7770d43c9cc973c622d67da3a65d05f9eacfaf8f267c81fefc00a0593b95f"),
    17311604107: (50494408695, 3239, "aa92b53f74f17ebaefa987a961ade05793ff99ba8f671143678e22bb86f64833"),
    # GEO-05: frozen warm-episode observations and wet/stability experiments.
    17311742819: (50493768033, 110136, "3335cec84f118bd45cd8fd5483fa16bc1fcdd615f4c4e2f3b5c6becaefb14ce9"),
    17312085452: (50493043291, 51242, "bbc4ca45cd701ba9290d2d0243877d3f1e2b6e03e367c9b605f94f30cd47b3cb"),
    17310724176: (50492053038, 4407, "eae4a9f410fd4832269ef56dff36cde82c9f9012d2c73603e999dd749b19b0f8"),
    17311806206: (50492510344, 3122, "61231a0e641d1c49df6027e0d07497783ade07045dffa5be75c3376e9ca1f07e"),
    17311481752: (50491804491, 7985, "19b57a0c57836f9681568d8e805d1641e8694411d45988c56e4c37de5d35eeeb"),
    # RC4 station terrain original reports.
    17311462414: (50491955641, 1042, "20c3b155267dfa2753b822d5366a6bc87ea0d534059ff5212e422b23ec89da22"),
    17311813920: (50493991785, 1554, "e2b8a1ee2697569c35b5e62c0ee2e43d458e937da6fd5a77a38b29ca1f43141b"),
    17313240022: (50494942183, 1443, "2cf22abb9a116e8df7ac8344510c6859e2083cc75c87c178c5aa4eedcf8b248e"),
    # GEO-05: exact decoded and mass-energy evidence.
    17308880737: (50484955862, 1771, "eba806a7f606f0c48ca82ffd9128b223d573acffab6e62bc3fd646b280039175"),
    17311396163: (50491293112, 9523, "a919ad35a0789c57bfa9636f35e64220c06757e18f436560d76b5d8ca5ef9c3b"),
    17309782276: (50488304048, 16131, "84a9d2dced4e2ebee8013632250b138622a6d900fce1b172abcce4a1240d5a3b"),
    17310362284: (50488835120, 3868, "7d21531678c9902f5e9e9b1ef3b4e41b2bcf72d0abdc24c16b4b5013a5bdacb3"),
    17311240759: (50490786574, 2455, "cd5dbb07ecbb106556f49e24ffdab9e9d2e8d997d9a0a8350b173b83e46ef27a"),
    # Frozen ALP regional and Grandvalira native profile pilots.
    17232229862: (50309732112, 42586, "151cd8b214ea43cb047f315517594a8c527162187bd5a87b358f37663338d79f"),
    17238805970: (50323395023, 63274, "6ac77bf833a03c27b0abec2804e33f0cfcc8c33dbd1dc30aa44b54f394a84777"),
    # Native GFS original and hourly reconstruction.
    17308970229: (50484637696, 2169, "3ce607682e1d7e05adff5472c9c4af8b091a40c5bfce0c7ec8704ccb3e33b96a"),
    17308820820: (50484893404, 4175, "e86540525c64ba6e802871cdbb75a254bae8d910fc5c6b2111b805c006992e5e"),
    17214173306: (50271222528, 22133, "9949d85397a3a2fc21c307e063c4e4b40ac187ae1f04a69a5ac7adc2ae379fd7"),
    17216442581: (50274762434, 23072, "7fb5a0806e3369ff8922bed61cd95fdbd148644eda963303107537c3f8041780"),
    # GEO-05: original forcing, frozen geometry, horizon and derived replays.
    17302904226: (50471532961, 86450, "819d119bef8394cd8c8a48b0e38a67df6edabe670045f56e8ca8284e2dbbe4c4"),
    17238009090: (50322625501, 985457, "62ddb360a1d8ee0058317be7e8b59de0cba2b1c44f90f324c700c6d12ce1a5aa"),
    17304133904: (50474709033, 387554, "40a13ef5f34ce339b87aeeeec1409c4a1aaf175753ab6937db1231cdae6f51d7"),
    17305798060: (50477975713, 1659, "ba3cac687815bdd6505f5e12152613212b654f5680c89f82ac4a0d8cca6d0a86"),
    17306023376: (50478625211, 42633, "5fb59cc681d8e1d4b09b845ef8407e5c298c66a249a5879b7fccaf12b76ab794"),
    17307520137: (50480979539, 16948, "a96473d6212a3c85738de48c2e053f052f74f4c5111739a06ac8a31243e7ca21"),
    17306374615: (50480979539, 3482284, "a4164710272131e531a1e8360e38313b8f7f779b280638b5a5b631fb436601be"),
    # IFS 0.1-degree frozen pressure-index comparison (raw indexes, no GRIB values).
    17309379996: (50488193443, 5813, "9155a20a81a303030e2ee48a0a070e778edcaa8e3ace2e29302953a4f12e8eb3"),
    # GEO-OBS diagnostic receipt only, not satellite assets or observed snow.
    17315521949: (50501719736, 8657, "e6bdb5604488288b3a759d3eedc8235a4de85f4f78e09145ed8b66ebec7ec195"),
    # XEMA: immutable autumn pressure/temperature/humidity reference capture.
    17306563302: (50480704379, 202170, "8583b442e771b9cc8861f8b8cdb42564fd785538159d605c8ebe8034868c87af"),
    # Native IFS72 wet-bulb/wind eligibility and synthetic hydraulic dispatch.
    17319057531: (50511290384, 23312, "dc396dd4b2482ff8eba7a77368d3ef6059dc1b67b030836ffb1d7b4c2fc5aace"),
}


def load_pinned(path=Path(__file__).with_name("pinned_artifacts.tsv")):
    """Artifacts named by ID in scripts or workflows (#259): kept before GitHub deletes them."""
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or not line:
            continue
        artifact_id, run, size, digest, _expires, _name = line.split("\t")
        if len(digest) != 64 or int(artifact_id) in out:
            raise ValueError("invalid pinned artifact row")
        out[int(artifact_id)] = (int(run), int(size), digest)
    return out


PINNED = load_pinned()
if PINNED.keys() & ARTIFACTS.keys():
    raise ValueError("artifact registered twice")
ARTIFACTS.update(PINNED)


def archive_path(artifact_id, run, digest):
    if artifact_id in PINNED:
        return f"alp/runs/pinned/{run}/{artifact_id}-{digest}.zip"
    namespace = {17306563302: "xema-pressure", 17309379996: "ifs-pressure"}.get(artifact_id, "radiation")
    if artifact_id in (17232229862, 17238805970):
        namespace = "regional-profiles"
    if artifact_id in (17311462414, 17311813920, 17313240022):
        namespace = "station-terrain"
    if artifact_id == 17313290708:
        namespace = "station-profiles"
    if artifact_id == 17313614425:
        namespace = "ifs-atmosphere"
    if artifact_id == 17315521949:
        return f"geo/runs/geo-obs-e1b/{run}/{artifact_id}-{digest}.zip"
    return f"alp/runs/{namespace}/{run}/{artifact_id}-{digest}.zip"


def preserve(store, artifact_id, data):
    run, size, expected = ARTIFACTS[artifact_id]
    digest = hashlib.sha256(data).hexdigest()
    if len(data) != size or digest != expected:
        raise ValueError("artifact size or SHA-256 mismatch")
    rel = archive_path(artifact_id, run, digest)
    status = store.put(rel, data)
    meta = store.stat(rel)
    if not meta or meta["sha256"] != digest or meta["size"] != size:
        raise RuntimeError("archive metadata verification failed")
    if store.get(rel) != data:
        raise RuntimeError("independent archive readback differs")
    receipt = {"artifact_id": artifact_id, "run_id": run, "sha256": digest,
               "bytes": size, "path": rel, "status": status, "readback_verified": True}
    return receipt


def archive_one(store, artifact_id, download=None):
    """Existing immutable copies remain usable after Actions expiry."""
    run, size, expected = ARTIFACTS[artifact_id]
    rel = archive_path(artifact_id, run, expected)
    meta = store.stat(rel)
    if meta is not None:
        if meta["sha256"] != expected or meta["size"] != size:
            raise RuntimeError("archive metadata verification failed")
        data = store.get(rel)
        if len(data) != size or hashlib.sha256(data).hexdigest() != expected:
            raise RuntimeError("archive readback digest mismatch")
        return {"artifact_id": artifact_id, "run_id": run, "sha256": expected,
                "bytes": size, "path": rel, "status": "verified_existing", "readback_verified": True}
    # Require known available quota before first upload of the large atmospheric ZIP.
    if (artifact_id in (17313614425, 17316176022) or artifact_id in PINNED) and check_quota(store.quota(), size) is not True:
        raise RuntimeError("insufficient or unknown quota for native IFS evidence")
    if download is None:
        download = download_original
    return preserve(store, artifact_id, download(artifact_id))


def download_original(artifact_id):
    with tempfile.TemporaryDirectory() as d:
        target = Path(d) / "original.zip"
        with target.open("wb") as out:
            subprocess.run(["gh", "api", f"repos/bionic0x/meteoportinatx/actions/artifacts/{artifact_id}/zip"],
                           stdout=out, check=True)
        with zipfile.ZipFile(target) as z:
            if z.testzip() is not None:
                raise ValueError("ZIP CRC mismatch")
        return target.read_bytes()


def restore_zip(store, artifact_id, target):
    """Read only from the verified private archive; never download from Actions."""
    run, size, expected = ARTIFACTS[artifact_id]
    rel = archive_path(artifact_id, run, expected)
    meta = store.stat(rel)
    if not meta or meta["sha256"] != expected or meta["size"] != size:
        raise RuntimeError("archive missing or metadata differs")
    data = store.get(rel)
    if len(data) != size or hashlib.sha256(data).hexdigest() != expected:
        raise RuntimeError("archive readback digest mismatch")
    # Verify the original container without extracting its members.
    import io
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if z.testzip() is not None:
            raise ValueError("ZIP CRC mismatch")
    with target.open("xb") as f:
        f.write(data)
    return {"artifact_id": artifact_id, "sha256": expected, "bytes": size,
            "readback_verified": True, "source": "private_drive_archive"}


def archive_all(store, artifact_ids=None):
    """Retry the cumulative registry without letting one bad artifact starve later ones.

    Every successful receipt retains the original byte-readback gate. Report only
    the artifact ID and exception type on failures; the run still fails closed.
    """
    failures = []
    for artifact_id in ARTIFACTS if artifact_ids is None else artifact_ids:
        try:
            print(json.dumps(archive_one(store, artifact_id)), flush=True)
        except Exception as exc:
            failures.append(artifact_id)
            print(json.dumps({"artifact_id": artifact_id, "status": "FAILED",
                              "error_type": type(exc).__name__,
                              "readback_verified": False}), flush=True)
    if failures:
        raise RuntimeError(f"archive reconciliation failed for {len(failures)} artifact(s): {failures}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--restore", type=int, choices=ARTIFACTS)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if (args.restore is None) != (args.out is None):
        parser.error("--restore and --out are required together")
    store = GDriveStore()
    if args.restore is not None:
        print(json.dumps(restore_zip(store, args.restore, args.out)))
        return
    archive_all(store)


if __name__ == "__main__":
    main()
