# LI/FCI historical authenticated pilot retirement (#259)

These six PR-triggered workflows were single research pilots on #720. Retire the workflow definitions on the development branch, not the underlying scientific scripts, tests, original commits, runs, archives or receipts. Historical OAuth validation is not authorization for new PR-triggered credentials. No schedule or replacement authenticated workflow is activated.

| Retired workflow | Original blob | Evidence run |
|---|---|---|
| `.github/workflows/geo-obs-fci-crop-trial.yml` | `7cd537ca91ed32ddbb921a758a38c9e26893f88b` | [50825256461](https://github.com/bionic0x/meteoportinatx/actions/runs/50825256461) |
| `.github/workflows/geo-obs-li-v3-historical-recovery.yml` | `29c61262c59094ae608508d196d8c360ebadebf4` | [50820737808](https://github.com/bionic0x/meteoportinatx/actions/runs/50820737808) |
| `.github/workflows/geo-obs-li-v3-native-persist.yml` | `4413e8b3fa8a51979f3b49e654beb38f8d4eccd5` | [50815673705](https://github.com/bionic0x/meteoportinatx/actions/runs/50815673705) |
| `.github/workflows/geo-obs-li-v3-oauth-candidate.yml` | `f450c51a6918ca37ddc1be786debe1cd88e38f2b` | [50814561378](https://github.com/bionic0x/meteoportinatx/actions/runs/50814561378) |
| `.github/workflows/geo-obs-li-v3-persistence-trial.yml` | `4bf7a311b5539b4738abffba58bd7e52e3e76987` | [50814390217](https://github.com/bionic0x/meteoportinatx/actions/runs/50814390217) |
| `.github/workflows/geo-obs-li-v3-restore-evidence.yml` | `92ee1ccabee029b183d9e34b8bc1144ca0b189a2` | [50821937858](https://github.com/bionic0x/meteoportinatx/actions/runs/50821937858) |

Baseline commit: `f2332cddf7dfd57484aaa32e56c74488c7277276`.

The joint LI–FCI schedule-only candidate (#773) and the existing credential-free LI archive/sequence regressions remain intact. Historical runs are not recurrence certification. Future live execution requires separately approved main publication and activation, least-privilege review, and private immutable archive readback. This is a scoped mitigation, not closure of #259; repository-wide workflow inventory and permanent climatology receipt checks remain open.
