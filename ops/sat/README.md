# Independent Linux user timer

Install only after main accepts adaptive=true. Requires an always-on host with systemd, Python 3.10+ and authenticated gh with Actions read/write access to bionic0x/meteoportinatx. No NASA, Drive or EUMETSAT secrets on this host. For unattended operation ensure the user manager runs after logout and gh can authenticate noninteractively.

From the repository root:

```sh
gh auth status
gh workflow view sat-hour.yml --repo bionic0x/meteoportinatx --yaml | grep adaptive
install -Dm700 scripts/sat_watch.py ~/.local/lib/meteoportinatx/sat_watch.py
mkdir -p ~/.config/systemd/user
install -m644 ops/sat/sat-watch.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now sat-watch.timer
systemctl --user list-timers sat-watch.timer
journalctl --user -u sat-watch.service
```

The check skips recent runs and runs pending for up to 30 minutes. Older pending runs are treated as stuck: they are logged and no longer block new requests. A stuck run may still hold the workflow concurrency group, so if `Ignoring stuck run` repeats in the journal, cancel that run by hand. GitHub capacity still limits actual observation times. Do not run a second timer for the same repository. Verify six launch opportunities and inspect paired observation times before relying on cadence. Disable with `systemctl --user disable --now sat-watch.timer`.
