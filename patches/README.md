# Herspers engine patches

`upstream.json` pins original engine changes over the archive in `upstream.lock.json`. Each entry identifies an exact file preimage, unified diff and result SHA-256. No third-party shader-pack programs are included.

Builds call `python3 tools/prepare_upstream.py`. It verifies the original archive, unpacks it into a separate temporary tree, checks and applies each patch, and atomically retains the result under `.cache/herspers-upstream/<commit>-<patch-hash>`. The original source cache and archive remain intact. `Cargo.lock` cannot be patched. A prepared tree with edits or unknown provenance is preserved and refused; use a fresh cache location for deliberate experiments.

GitHub renamed the upstream archive prefix from `horizon-android` to `starling`.
The fetcher recognizes both verified SHA-256 values for the same pinned commit.
To reproduce them in a Git checkout of the upstream repository, set `revision`
to the commit in `upstream.lock.json` and run the following for each prefix.

```sh
git archive --prefix="$prefix-$revision/" "$revision" | gzip -n | sha256sum
```

The [Litematica guide](../docs/herps/java-mods.md#use-the-guide-in-single-player-or-on-a-server)
uses the client's world-space lines and Horizon's player command queue. To test
the patched client from the prepared source directory, run
`cargo +1.95.0 test --locked -p horizon-client --bin horizon-client --no-default-features game::litematic::`.
For the optional launcher handoff test, set `HERPS_TEST_LITEMATIC_PLAN` to the
absolute path of a staged region file and append `-- --include-ignored --nocapture`.

The shader changes supply camera/player frame inputs and per-draw rendered-item IDs, and load encoded image inputs declared by the public `texture.*` properties format, bind per-stage sampler overrides, preserve logical render attachments, and retain the default noise texture when no override is supplied. Texture count, encoded/decoded memory and device dimensions are bounded. Tests use original generated images/programs; opt-in tests consume external packs as unchanged black-box inputs.

Underlying Horizon code is MIT licensed, copyright Ludovic Marie and the Horizon contributors, with its original license retained in `licenses/Horizon-LICENSE.txt` and copied into native packages. These engine patch additions follow that component's MIT license; the independent Herspers launchers and development tools retain the repository's GPLv3 license. Complementary and BSL remain separate products under their authors' terms.
