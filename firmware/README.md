# Build this Glove80 layout

From the repository root, use Python 3.9+ and a local Docker engine with Buildx.
On Apple silicon, use the native Linux ARM64 platform in OrbStack.

```sh
./build --check
./build
```

The first command checks the two exports without Docker. The second repeats
those checks, builds both halves and prints the path and SHA-256 of the verified
file. Look for `dist/glove80-v26.09-<hash>.uf2`. The suffix comes from the file
contents. Git ignores the output directory. The build stops at the local file.

The first run downloads the pinned firmware source and toolchain. Docker caches
that stage for later keymap edits. The compiler runs without network access and
the build uses no device mounts.

## Inputs

- Keep `keymap.json` and `keymap.zmk` in sync. The check compares the layer order,
  80 bindings per layer, custom behaviours and custom device tree. It recognises
  the Layout Editor shortcuts used in this fork.
- The builder copies `keymap.zmk` to a temporary `glove80.keymap`. It translates
  the JSON overrides `HID_POINTING=y` and `HID_FULL_CONSUMER_REPORT=y` into
  `CONFIG_ZMK_POINTING=y` and `CONFIG_ZMK_HID_CONSUMER_REPORT_USAGES_FULL=y`.
  It checks both compiled configurations. If you add an override, extend the
  mapping in [the build script](../build) before building.
- Sunaku's layout version and MoErgo's firmware version are independent.
  The script pins [MoErgo ZMK v26.09](https://github.com/moergo-sc/zmk/tree/v26.09)
  by tag and commit. Update both together when changing firmware.

The [vendor build](https://github.com/moergo-sc/glove80-zmk-config) combines
the left and right images. The script checks both Glove80 family IDs and UF2
block sequences before publishing the result to `dist/`. Hardware behaviour
still needs a separate check. When switching from basic to full consumer
reports, Bluetooth hosts may cache the previous report format. See
[ZMK's pairing guidance](https://zmk.dev/docs/features/bluetooth#refreshing-the-hid-descriptor).
