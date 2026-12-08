# 306gapps-assets

Google apps dumped from Pixel OTA images, published as manifests plus payloads
for [306gapps](https://github.com/306gapps/306gapps) to build from.

A workflow watches Google's OTA listing. For every supported Android version it
finds the newest generic Pixel build, and for any it has not seen it downloads
the OTA, splits `payload.bin`, extracts the partitions, sorts the files into
packages, and publishes a release.

## Support window

**Android 13 through the current release.** The window is defined by which
`packages/a<N>.yaml` files exist -- add a definition file and that version is
covered, delete one and it is not. Nothing else needs changing.

| Android | API | definitions | verified against a real dump |
| --- | --- | --- | --- |
| 17 | 37 | `packages/a17.yaml` | yes - `cubs` CD1A.260905.001.B1 |
| 16 | 36 | `packages/a16.yaml` | not yet |
| 15 | 35 | `packages/a15.yaml` | not yet |
| 14 | 34 | `packages/a14.yaml` | not yet |
| 13 | 33 | `packages/a13.yaml` | not yet |

Only the Android 17 definitions have been checked against an actual dump. The
rest were derived from them and are hypotheses: Google moves apps between
`/product` and `/system_ext` and renames directories between releases. The first
workflow run for each version refuses to publish on an API mismatch and lists
every unclaimed apk, apex and jar; work through that list, then delete the notice
at the top of the file.

A structural change worth knowing about: on Android 17 the bulk of GMS Core
ships as a 148 MB **apex** (`product/apex/com.google.android.gmssystem*.apex`)
and `priv-app/PrebuiltGmsCore/` holds only the Chimera modules. Older releases
ship it as an apk. Every definition file carries both globs, so whichever the
dump actually contains is what gets claimed.

Every Pixel from the 7 on is 64-bit only, and from CP4A.261105 its apex carries
no `armeabi-v7a` libs. PackageManager will not install a multiArch app that
lacks an ABI the device runs natively, so that apex leaves a 32+64-bit phone
without GMS. `packages/a17.yaml` therefore names a **donor** under
`android.donor`: the dump also pulls the Pixel 6a's OTA and `tools/graft.py`
swaps its apex in before the manifest is built. The manifest records the donor
under `release.source.donor`.

## Layout

The payloads do **not** live in git. A full gapps set is roughly a gigabyte per
build, and git keeps every version of every binary forever — a year of monthly
dumps would put this repo into the tens of gigabytes and make it unclonable.

| where | what |
| --- | --- |
| `main` | tooling, package definitions, and `index.json` — the catalogue the builder reads first |
| `a16`, `a17`, … | one branch per Android version, holding `releases/<id>/manifest.json` |
| GitHub Releases | the actual payloads, one release per Pixel build |

So git holds only small, diffable, reviewable text, and the builder pulls just
the payloads a user actually selected.

## Package definitions

`packages/a<version>.yaml` decides what a "package" is. Each one claims files
from the dump by glob:

```yaml
  - id: gsa
    name: Google Search and Assistant
    category: apps
    requires: [gmscore]
    removes:
      - product/app/QuickSearchBox
    include:
      - product/priv-app/Velvet/**
      - product/etc/permissions/com.google.android.googlequicksearchbox.xml
```

| key | meaning |
| --- | --- |
| `include` | globs claiming files; `*` stops at `/`, `**` does not |
| `requires` | packages pulled in automatically |
| `conflicts` | packages that cannot be installed alongside |
| `carry` | payloads shipped that are not in the dump; see `carried/` |
| `exclude` | top-level list of directories deliberately not shipped, so they stop being reported as unclaimed |
| `package` | Android package id, or a list of them, for clearing app data on uninstall |
| `removes` | install paths the installer deletes (or masks, for modules); list every partition an app may live on, since the installer skips whichever are absent |
| `required` | always installed, cannot be deselected |
| `default` | starts selected in the picker |
| `props` | build properties to apply; `{gms_version}` is read from the dump |

Compilation artifacts (`oat/`, `.odex`, `.vdex`, `.art`, `.dex`, `.prof`) are
never claimed. An odex records the checksums of the boot classpath it was
compiled against, and every custom ROM has a different one, so ART rejects it
and compiles the apk itself regardless. A profile would survive the move, but
its only benefit is compiling hot methods sooner, and a slow first boot after
flashing is expected anyway. None of them change *what* is installed. For the
`ota` target they are worse than useless, since the ROM build runs its own
dexpreopt.

A file may be claimed by exactly one package. Anything left unclaimed is
reported, and unclaimed **apks** raise a workflow warning — that is how a newly
added Google app surfaces instead of silently going missing.

## Granularity

A package is one app, not one theme. Bundling Switch Access with the screen
reader, or the document picker with Files, forces someone who wants one to take
the other -- and the second is often the more invasive of the two. Where several
files genuinely belong to one app, they stay together: an app's permissions
file, its native libraries and its offline data are not separately useful.

Apps that Play installs on any device, in the right variant, are not shipped at
all. The camera is the clearest case -- 890 MiB, Pixel-only, and Play has the
build matching the model -- and YouTube is the same argument at 243 MiB.

## Adding a new Android version

1. Copy the previous `packages/aN.yaml` to the new version and update `android:`.
2. Trigger `dump` manually with the new major version.
3. It will fail if the definitions declare the wrong API level, and warn about
   every apk the definitions do not claim. Work through that list.
4. For anything that matched nothing, run `suggest_globs.py` against the dump's
   manifest and `unclaimed.txt`. A package matches nothing for two very
   different reasons -- the glob is wrong for this release, or the app is simply
   not on this device -- and only the first is a bug.
5. Re-run until the warnings are ones you have decided to ignore.

## Tools

| tool | what it does |
| --- | --- |
| `tools/pixel.py` | parse Google's OTA listing, pick the newest generic build |
| `tools/plan_dumps.py` | work out which supported versions need a dump |
| `tools/fetch_busybox.py` | republish the static busybox the installer bundles |
| `tools/extract.py` | OTA zip → `payload.bin` → partition images → file tree |
| `tools/build_manifest.py` | sort the tree into packages, emit `manifest.json` + payloads |
| `tools/publish_index.py` | add a release to `index.json`, retire old ones |
| `tools/rebuild_index.py` | reconstruct `index.json` from what is actually published |
| `tools/suggest_globs.py` | for packages that matched nothing, say whether the glob is wrong or the app is absent |
| `tools/prune_release.py` | remove release assets no manifest references |
| `tools/check_fresh.py` | report releases built from definitions since edited |
| `tools/axml.py` | read package id and version from a compiled AndroidManifest |
| `tools/build_microg.py` | resolve, verify and package the microG release |
| `tools/publish_flavor.py` | record the microG release in `index.json` |

Each runs standalone, so the pipeline can be driven by hand when the workflow
needs debugging:

```
python3 tools/plan_dumps.py --packages packages --index index.json
python3 tools/pixel.py --list-devices
python3 tools/pixel.py --device cubs > build.json
python3 tools/extract.py --url "$(jq -r .url build.json)" \
                         --sha256 "$(jq -r .sha256 build.json)"
python3 tools/build_manifest.py --tree work/tree --packages packages/a17.yaml \
        --assets out/assets --out out/manifest.json \
        --device cubs --build "$(jq -r .build_id build.json)"
```

`extract.py` needs `payload-dumper-go`, `erofs-utils` (Android 13+ images) and
`e2fsprogs` (older ext4 images). Building `payload-dumper-go` also needs
`liblzma-dev`, because it depends on a cgo xz binding.
`python3 tools/extract.py --check-tools` reports what is missing.

**erofs-utils must be 1.8 or newer.** 1.7.1, which Ubuntu ships, silently
truncates large files during extraction and still exits zero -- it cut 24 KiB
off a 148 MiB apex and reported success, producing a package that looked fine
and could not install. `--check-tools` refuses a version known to be affected,
CI builds 1.9.4 from source, and `build_manifest.py` independently verifies that
every apk, apex and jar it claims is still a readable archive. That last check is
the one that does not depend on knowing which versions are broken.

A dump is disk-hungry: the OTA, the payload, the split images and the extracted
tree are each several gigabytes. Pass `--reclaim` to delete each one as soon as
it has been consumed, which roughly halves the peak and is what CI uses. Without
it, nothing is deleted and a second run reuses the intermediates.

## Testing

```
cd tools && python3 -m unittest discover -p 'test_*.py'
```

The glob matcher and the OTA parser are both covered. The extraction step is
exercised by the workflow rather than by unit tests, since it needs multi-gigabyte
inputs.

## Staying in step with the definitions

Editing `packages/a<N>.yaml` changes nothing already published: the release keeps
serving the removals, package ids and globs it was built with, and nothing about
it looks stale from outside. Each manifest therefore records the digest of the
definitions it came from, and `tools/check_fresh.py` compares that against the
files as they stand. CI runs it on every push, so an edit that needs a re-dump
says so rather than sitting unnoticed.

## Stubs

Google ships a few apps as a stub beside the real apk -- Chrome, WebView and the
Trichrome library -- so the app has a system entry Play can update in place. The
dumper marks them: an apk declaring the same package id as a much larger one in
the same release is a stub. Shipping a stub without the apk it stands in for
would leave a system entry that cannot start, so that is an error rather than a
warning.

A stub cannot be manufactured. Play will only install over one signed with the
same key, and Google's are signed with Google's.

## microG

microG is published as one release that installs on any supported Android
version, not per Pixel build. `microg/microg.yaml` names each package, where
its apk comes from, the signing certificate it must carry, and the permission
and sysconfig files in `microg/etc/` that go with it.

The `microg` workflow runs daily. `tools/build_microg.py --resolve-only` works
out the release id the current upstream apks would produce; the id hashes every
apk URL plus the definitions, so if it matches the one in `index.json` there is
nothing to do. Otherwise it downloads each apk, refuses any signed by a
different certificate than the one pinned, unpacks GmsCore's arm64 libraries
beside it, and checks every privileged permission the apks request against our
allowlists using the runner's Android SDK. A gap there would bootloop an
enforcing device, so it fails the build rather than warning.

Payloads go to the single `microg` GitHub release (and R2), the manifest to
`releases/<id>/` on the `microg` branch, and the entry to `flavors` in
`index.json`, not `releases`: builders from before microG would otherwise
offer it and then refuse to install it on anything but Android 13. A change of
microG version also adds a line to `changelog.json`.

microG Services and the Services Framework proxy go to `/system`, with their
permission files beside them: Android only reads a priv-app's allowlist from
its own partition, and the build counts only those. The companion and stores go
to `/product`. `synth/MicroGLocationOverlay.apk` (built by `tools/mk_overlay.sh
microg-location MicroGLocationOverlay.apk`) pins network location and the
geocoder to microG; stock AOSP selects it anyway, but some device trees pin a
vendor provider. Fused location is left to the framework, since pinning it to a
provider that is not direct-boot aware breaks location before unlock.

If upstream rotates a signing key the build fails until someone checks the new
key and updates both `cert:` and the matching `sha256-cert-digest` in the
permission files.

## busybox

The recovery installer bundles a static busybox so it runs against one
predictable toolset rather than whatever a given recovery provides. We
republish the build from [Magisk](https://github.com/topjohnwu/Magisk), which is
well tested across exactly the devices and recoveries this targets.

BusyBox is GPLv2. Republishing the binary carries the obligation to offer the
corresponding source, which the `NOTICE` published alongside it does, and which
the builder copies into every recovery zip.

## Licensing

The apps published here are Google's, under Google's terms. Redistributing them
is not something Google licenses — this repo exists on the same footing as every
other gapps distribution. Fork it and run your own if that matters to you.
