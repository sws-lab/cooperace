# The SV-COMP archive

This document is for the maintainers of CoOpeRace who prepare its archive for SV-COMP. It describes two tasks:
[building and checking the archive](#building-and-checking-the-archive), and
[uploading it to Zenodo](#uploading-the-archive-to-zenodo). [`running.md`](running.md) says how to run CoOpeRace.

SV-COMP finds the archive of a verifier through its entry in
[fm-tools](https://gitlab.com/sosy-lab/benchmarking/fm-tools), which for CoOpeRace is `data/cooperace.yml`. The entry
lists the versions of CoOpeRace, each with the DOI of its archive and the Ubuntu packages that it needs. Before an
archive can be registered there, the continuous integration (CI) of fm-tools checks it.

## What the archive contains

`dist/cooperace.zip` contains one directory, `cooperace/`, with:

- the launcher `cooperace`, `src/`, `conf/`, `lib/`, `docs/`, the README, the licenses and notices, and the lock files
  `tools.txt` and `tools-checkers.txt` with `tools-options.json`, all as committed;
- the components of `tools.txt` and WitnessLint, under `tools/<name>/` ([`components.md`](components.md));
- `smoketest.sh`, with the property file and the program that it uses, and the files for the self-test of WitnessLint;
- `VERSION`, with the name of the version in fm-tools and the output of `git describe --always --dirty`, which
  `./cooperace --version` prints.

[`scripts/svcomp-dist.sh`](../scripts/svcomp-dist.sh) builds it from the commit `HEAD`. The same commit gives the same
zip file.

## Building and checking the archive

Before you start, [install the components](components.md#the-lock-files) and commit all changes to tracked files. The
scripts need PyYAML for `python3`, and the checks need Docker. Then run:

```bash
make svcomp
```

This command

1. reads from the fm-tools entry the version that takes part in SV-COMP 2027 (its `tool_version`) and the packages that
   this version requires ([`scripts/sv-comp/fmtools-entry.py`](../scripts/sv-comp/fmtools-entry.py)). It refuses a
   version with `full_container_images`, for which the CI checks no package;
2. builds `dist/cooperace.zip`;
3. makes the [two checks](#the-two-checks) of the archive in Docker.

It fails if a step or a check fails.

### Variants

These variables change what is built and checked, for example `make svcomp CONF_VARIANT=<name>`:

| Variable | Effect |
|---|---|
| `FMTOOLS_ENTRY=<path or URL>` | Reads this file instead of `data/cooperace.yml` on the main branch of fm-tools. |
| `CONF_VARIANT=<name>` | Packs `conf/svcomp27-<name>.json` as the default conf, with the components of `tools-pool.txt` that it runs. The fm-tools entry must then list their packages too. |
| `WITNESS_MODE=strict` | Packs the strict form of the [witness table](../conf/README.md#the-witness-table-confwitnessesjson). With the default conf, this has an effect only if WitnessLint fails. |
| `ALLOW_BRACKET_CONF=1` | Accepts a conf of the bracket mode, to compare archives. Never submit such an archive. |
| `ALLOW_DIRTY=1` | Builds from the working tree, with its uncommitted changes. Never submit such an archive. |
| `DOCKER_RUN_OPTIONS=<options>` | Passes further options to `docker run`, such as `--cpuset-cpus 8-11`. |

Without `ALLOW_BRACKET_CONF`, the conf in the archive must be a submission conf: every property in the first-verdict
mode, and every component with a limit of its own
([`scripts/sv-comp/submission-conf.py`](../scripts/sv-comp/submission-conf.py)). `VERSION` names the variant of an
archive: `conf-<name>`, `witnesses-strict`, `bracket-conf` or `-dirty`.

### The two checks

The CI of fm-tools (`ci/.gitlab-ci.yml` there) checks an archive in two environments. `make svcomp` builds an image of
each from [`scripts/sv-comp/Dockerfile`](../scripts/sv-comp/Dockerfile) and runs it as root with
`docker run --privileged`, which the CI's setup of the cgroups needs:

| | Check 1 | Check 2 |
|---|---|---|
| Image | `cooperace-smoketest`, made from `ubuntu:26.04` | `cooperace-smoketest-competition`, made from the competition image `user:2027` |
| CI job | `smoke-test` | `check-installed-required-packages-2027` |
| Packages | installs those of the CI job and the `required_ubuntu_packages` of the entry | installs none; each required package must be in the image |
| Runs | `./smoketest.sh` | `./smoketest.sh`, then the self-test of WitnessLint, then the task of `smoketest.sh` under `runexec` |

Both base images are pinned by their digest.

`./smoketest.sh` runs `./cooperace` on one task and requires the right verdict and a witness. It needs no `runexec`,
because BenchExec can make the containers of the components as root.

In its self-test, the bundled WitnessLint must accept a valid witness and reject an invalid one.

The last part of check 2 runs the task as the competition does, with `./cooperace` under `runexec`: `/` is read-only,
`/home` is hidden, the directory of the archive is an overlay, and the run has 900 s of CPU time and 15 GB of memory. A
limit of 5000 processes and threads is added ([`running.md`](running.md#calling-runexec-directly)). The run must give
the same verdict and a witness, and CoOpeRace must have checked the witness with WitnessLint. This `runexec` is that of
the bundled BenchExec wheel. It is installed as `/usr/bin/runexec`, the path to which BenchExec's AppArmor profile
grants user namespaces on a host that restricts them.

The CI downloads the archive by the DOI of the version. `make svcomp` checks the local `dist/cooperace.zip` in its
place. Both checks print which archive they ran, with its `VERSION` and MD5 sum.

Docker reuses the layers of earlier builds. For a completely fresh run, clear its build cache first with
`docker builder prune --all --force`, which empties the build cache of the whole machine.

### Working in the images

After `make svcomp`, the steps of check 1 can be run by hand in a shell in its image:

```bash
docker run --rm -it --privileged --platform linux/amd64 cooperace-smoketest /bin/bash
ci-smoke-test        # in the container: sets up the cgroups and runs ./smoketest.sh in /opt/cooperace
```

Afterwards, `./cooperace` can be run in `/opt/cooperace`. For check 2, start `cooperace-smoketest-competition` with the
additional option `--tmpfs /opt/cooperace:exec` and run `competition-check`.

### The required packages in the fm-tools entry

[`scripts/sv-comp/required-packages.py`](../scripts/sv-comp/required-packages.py) computes the
`required_ubuntu_packages` for CoOpeRace's entry. They are the packages that the components of `tools.txt` and
WitnessLint declare in their own fm-tools entries, and those that CoOpeRace's own code needs, which
[`scripts/sv-comp/own-packages.txt`](../scripts/sv-comp/own-packages.txt) lists with the reasons.

```bash
python3 scripts/sv-comp/required-packages.py --why             # each package and who declares it
python3 scripts/sv-comp/required-packages.py --yaml            # the block for data/cooperace.yml
python3 scripts/sv-comp/required-packages.py --check <entry>   # compares the list with that of an entry, a path or URL
```

`--check` prints the missing and the extra packages, and exits with status 1 if there are any. `make svcomp` does not
run it.

The script reads the entries at the commit of fm-tools that `scripts/download-tools.py` reads, or from a checkout given
with `--fm-tools-dir`. It fails if an entry lists no version with the DOI in the lock file. It warns about a component
whose version is not declared for the image `docker.io/ubuntu:26.04` alone, because the component may then need more
than its packages. For an archive built with `CONF_VARIANT`, give the archive's lock file with
`--tools dist/cooperace/tools.txt`.

## Uploading the archive to Zenodo

[`scripts/sv-comp/upload-zenodo.py`](../scripts/sv-comp/upload-zenodo.py) uploads the archive as a new version of
CoOpeRace's Zenodo record. It takes two runs: the first makes a draft and uploads the archive, and the second publishes
the draft after you have checked it. A published version cannot be withdrawn, so the script publishes only with
`--publish`. It needs the Python package `requests`, which is in the extra `scripts` of
[`pyproject.toml`](../pyproject.toml).

1. Build and check the archive with `make svcomp`.
2. Create an access token at Zenodo with the scopes `deposit:write` and `deposit:actions`, and export it. The second
   scope allows the script to create new versions and to publish:
   ```bash
   export ZENODO_TOKEN="<your-token>"
   ```
3. Make the draft and upload the archive to it. `<record-id>` is a published version of the record:
   ```bash
   python3 scripts/sv-comp/upload-zenodo.py --record-id <record-id> --new-version --file dist/cooperace.zip
   ```
   The script prints the record ID of the draft, the DOI reserved for it, its page on Zenodo, and the command for the
   next step.
4. Check the draft on its page, and publish it with the printed command:
   ```bash
   python3 scripts/sv-comp/upload-zenodo.py --record-id <draft-id> --publish --file dist/cooperace.zip
   ```
   The script checks that the published record holds the archive and prints its DOI, `10.5281/zenodo.<draft-id>`.
   SV-COMP uses the archive once CoOpeRace's entry in fm-tools names this DOI.

To try the procedure first, pass `--sandbox`, which does the same at `https://sandbox.zenodo.org`. It needs a token of
the sandbox, whose DOIs start with `10.5072`.

### What the script does with the draft

- **Choice of the draft.** If the record already has a draft, the script uses it. It never creates a second one.
- **Files and metadata.** fm-tools accepts only a record with exactly one file. The script therefore deletes the files
  that Zenodo copies from the previous version, and stops if the draft holds any other file. It replaces the metadata
  with [`zenodo-metadata.json`](../scripts/sv-comp/zenodo-metadata.json) and takes the `version` from the archive's
  `VERSION`.
- **Running it again.** An archive that the draft already holds is not sent again, and the metadata is then left as it
  is, so that changes made while checking the draft are kept. An archive that the latest published version holds is
  refused.
- **A failed request to publish.** If the request fails without a clear refusal from Zenodo, the draft may have been
  published. Check its page before you run the script again.

`--help` describes these steps in detail and lists the other options.
