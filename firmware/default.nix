# Use the vendor's board definitions, pinned dependencies and UF2 combiner.
let
  firmware = import /src {};
  pkgs = import /src/nix/pinned-nixpkgs.nix {};
  half = board: firmware.zmk.override {
    inherit board;
    keymap = "${./glove80.keymap}";
    kconfig = "${./glove80.conf}";
  };
  left = half "glove80_lh";
  right = half "glove80_rh";
  combined = firmware.combine_uf2 left right;
in pkgs.runCommand "verified-glove80" {} ''
  for side in ${left} ${right}; do
    while read -r setting; do
      if ! grep -Fxq "$setting" "$side/zmk.kconfig"; then
        echo "Missing effective setting $setting in $side" >&2
        exit 1
      fi
    done < ${./glove80.conf}
  done
  mkdir "$out"
  cp ${combined}/glove80.uf2 "$out/"
''
