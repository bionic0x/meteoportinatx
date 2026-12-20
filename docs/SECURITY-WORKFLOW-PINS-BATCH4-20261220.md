# Fourth scoped SHA pin batch

Five ALP historical replay and validation workflows inspected at 919be4fd, same blobs in fd4993ea. Explicit contents/actions read, no secret references, no git push or persistent git checkout required. Preserve explicit read-only github.token for seed and original release retrieval; disable default checkout persistence. Pin 15 action occurrences to prior verified official action commits. No new provider requests, no change to archive data, tests, triggers, or permissions. More complex dashboard/H9 workflows excluded for individual review. Administrative protection remains unresolved.

- `.github/workflows/alp-microclimate.yml`
- `.github/workflows/alp-opening.yml`
- `.github/workflows/alp-snowmaking.yml`
- `.github/workflows/alp-validation.yml`
- `.github/workflows/alp-wind.yml`
