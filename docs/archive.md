# The SV-COMP archive

## SV-COMP Smoketests in Docker

1. Check the archive in the two environments in which fm-tools' CI checks it before it can be
   registered (`ci/.gitlab-ci.yml` of fm-tools):
   ```bash
   make svcomp
   ```
   The archive runs the default conf, `conf/svcomp27.json`; `CONF_VARIANT=<name>` packs
   `conf/svcomp27-<name>.json` in its place (`conf/README.md`). The conf must be a submission conf, in the
   first-verdict mode in every property
   ([`scripts/sv-comp/submission-conf.py`](../scripts/sv-comp/submission-conf.py)); the build refuses
   a conf of the bracket mode unless `ALLOW_BRACKET_CONF=1`, which builds an archive for comparison whose
   `VERSION` ends in `bracket-conf` and which must never be submitted.
   [`scripts/sv-comp/fmtools-entry.py`](../scripts/sv-comp/fmtools-entry.py) reads from CoOpeRace's entry in
   fm-tools, `data/cooperace.yml` on its main branch or `FMTOOLS_ENTRY=<path or URL>`, the version
   that the SV-COMP 2027 participation names as `tool_version`, as the CI does, and that version's
   `required_ubuntu_packages`; it fails if the version has `full_container_images`, for which the CI
   checks no package. The archive is built with that version's name in its `VERSION`. Then two images
   are built from [`scripts/sv-comp/Dockerfile`](../scripts/sv-comp/Dockerfile) and run as root with
   `docker run --privileged`, which the CI's cgroup setup needs:
   - **Check 1, `cooperace-smoketest`**, the CI job `smoke-test`: `ubuntu:26.04` by digest, the
     packages of the job's `before_script`, the version's `required_ubuntu_packages` installed with
     `apt install -y` as `fm-weck smoke-test --gitlab-ci-mode` installs them, and `./smoketest.sh` in the
     unpacked archive. `./smoketest.sh` runs `./cooperace` directly: as root, BenchExec makes each
     component's container without `runexec`.
   - **Check 2, `cooperace-smoketest-competition`**, the competition image `user:2027` by digest, in which
     nothing is installed: `dpkg --get-selections <package> | grep install` must succeed for each required
     package, as the CI job `check-installed-required-packages-2027` requires; then `./smoketest.sh`
     runs directly, and its task runs with `./cooperace` under `runexec` with the competition's options
     (`--read-only-dir / --hidden-dir /home --overlay-dir <archive> --set-cgroup-value pids.max=5000`,
     900 s, 15 GB), which must print the same verdict and a witness. That `runexec` is the bundled
     wheel's, at `/usr/bin/runexec`, the path to which BenchExec's AppArmor profile grants user
     namespaces on a host that restricts them.

   The CI's smoke test runs the archive of the version's DOI. Until that archive is uploaded, and
   whenever the DOI's archive was built from another commit, the local `dist/cooperace.zip` stands in
   for it; both checks print a line saying which archive they ran, with its `VERSION` and MD5 sum.
   The output is streamed to your terminal, and `make` returns non-zero if a check fails.
   `DOCKER_RUN_OPTIONS` passes further options to `docker run`, such as `--cpuset-cpus 8-11`.

   The archive is built from the commit `HEAD` (`scripts/svcomp-dist.sh`), which must have no uncommitted
   changes to tracked files; `ALLOW_DIRTY=1` builds a development archive from the working tree instead,
   and such an archive must never be submitted. The archive's file `VERSION` holds the version name and
   `git describe --always --dirty`, and `./cooperace --version` prints them.

2. To work in the CI image, start a shell in it and run the CI's steps by hand:
   ```bash
   docker run --rm -it --privileged --platform linux/amd64 cooperace-smoketest /bin/bash
   ci-smoke-test
   ```
   `ci-smoke-test` sets up the cgroups and runs `./smoketest.sh` in `/opt/cooperace`; afterwards
   `./cooperace` can be run there by hand. In the competition image, start the shell with
   `--tmpfs /opt/cooperace:exec` and run `competition-check`.

3. The entry's `required_ubuntu_packages` are computed by
   [`scripts/sv-comp/required-packages.py`](../scripts/sv-comp/required-packages.py): the union of the
   `required_ubuntu_packages` of every component of `tools.txt`, taken from the version of its fm-tools
   entry whose DOI `tools.txt` names, and of
   [`scripts/sv-comp/own-packages.txt`](../scripts/sv-comp/own-packages.txt), the packages the archive's
   own code needs, each with the reason. It warns about a component version whose
   `base_container_images` are not exactly `docker.io/ubuntu:26.04` or that has
   `full_container_images`, and fails, naming the component, when an entry lists no version with the
   DOI. It reads the entries at the commit of fm-tools that `scripts/download-tools.py`
   reads, or with `--fm-tools-dir` from a checkout of fm-tools:
   ```bash
   python3 scripts/sv-comp/required-packages.py --fm-tools-dir <fm-tools> --why   # each package and who declares it
   python3 scripts/sv-comp/required-packages.py --fm-tools-dir <fm-tools> --yaml  # the block for data/cooperace.yml
   python3 scripts/sv-comp/required-packages.py --fm-tools-dir <fm-tools> --check <path or URL of data/cooperace.yml>
   ```
   For an archive built with `CONF_VARIANT`, whose `tools.txt` can add components of `tools-pool.txt`, pass that
   lock file with `--tools dist/cooperace/tools.txt`.
   `--check` compares the computed list with that of the version the SV-COMP 2027 participation names,
   prints the missing and the extra packages and exits 1 if they differ. `make svcomp` does not run it.

If you want to force a completely fresh run (no cached layers), clear BuildKit cache data before re-running:
`docker builder prune --all --force`.

## Uploading the SV-COMP archive to Zenodo

`scripts/sv-comp/upload-zenodo.py` uploads the archive as a new version of CoOpeRace's Zenodo record
and, when asked, publishes it. It requires the Python `requests` package (`pip install requests`, or
`uv run --no-project --with requests python scripts/sv-comp/upload-zenodo.py ...`). The upload takes
two runs: the first makes the draft and uploads the archive, the second publishes the draft once you
have checked it.

1. Build the archive (`make svcomp` produces `dist/cooperace.zip`). On Zenodo it is always the file
   `cooperace.zip`, whatever the local file is called (`--upload-name` changes that), and the record
   holds no other file: fm-tools accepts a record with exactly one.
2. Export a Zenodo API token with the scopes `deposit:write` and `deposit:actions` (the second
   creates new versions and publishes):
   ```bash
   export ZENODO_TOKEN="<your-token>"
   ```
3. Make the draft of the next version and upload the archive to it; `<record-id>` is a published
   version of the record:
   ```bash
   python scripts/sv-comp/upload-zenodo.py --record-id <record-id> --new-version --file dist/cooperace.zip
   ```
   `--new-version` creates the draft (Zenodo's "New version") if the record has none. A draft made in
   the Zenodo UI or by an earlier run is used instead, and a second one is never made. Zenodo copies
   the previous version's files into the new draft; the script deletes them, and if the draft holds
   any other file it lists it and stops before changing anything. An archive that the latest
   published version already holds is refused. The draft's metadata is replaced by
   `scripts/sv-comp/zenodo-metadata.json`, with its `version` set from the archive's
   `cooperace/VERSION` (`--metadata FILE` to use another file, `--no-metadata` to leave it,
   `--metadata-only` to set it and upload nothing). The archive is sent with one `PUT` to the
   draft's `links.bucket` URL, streamed from disk, and the bytes sent are printed so you can keep an
   eye on Zenodo's slow ingestion. Afterwards the MD5 Zenodo reports must be that of the local file
   and the draft must hold that one file; otherwise the script exits 1, and the file in the draft
   must be uploaded again before the record is published. The script prints the draft's record ID,
   the DOI reserved for it, its page on Zenodo and the command of the next step.
4. Check the draft on its page, then publish it with the command the first run printed, which names
   the draft:
   ```bash
   python scripts/sv-comp/upload-zenodo.py --record-id <draft-id> --publish --file dist/cooperace.zip
   ```
   This run finds the archive in the draft, sends nothing, leaves the draft's metadata as it is (so
   changes made while checking it are kept), publishes the draft, checks that the published record
   holds the one file and prints its DOI, `10.5281/zenodo.<draft-id>`. A published version cannot
   be withdrawn, so the script publishes only with `--publish`. If the publish request fails without
   a clear refusal from Zenodo, whether the draft was published is unknown: check its page before
   running again, which refuses the archive if it was published.

Pass `--sandbox` to do the same against `https://sandbox.zenodo.org`, with a token of the sandbox;
its DOIs start with `10.5072`.
