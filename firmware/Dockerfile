# MoErgo's Linux toolchain, kept separate from the root diagram generator.
FROM nixos/nix:2.28.5@sha256:e2bff159b88c242722022a273d3832a4392f01dba35b796204d852b89042526e AS toolchain
ARG ZMK_VERSION
ARG ZMK_REVISION
RUN git clone --depth 1 --branch "$ZMK_VERSION" https://github.com/moergo-sc/zmk.git /src \
    && test "$(git -C /src rev-parse HEAD)" = "$ZMK_REVISION"

# Cache only the pinned toolchain before copying the personal keymap.
RUN printf '\n%s\n%s\n' \
    'extra-substituters = https://moergo-glove80-zmk-dev.cachix.org' \
    'extra-trusted-public-keys = moergo-glove80-zmk-dev.cachix.org-1:D8fhPJ1c3gkuckuyBLRtGYarCVptIDn4g5k8u91NbyM=' \
    >> /etc/nix/nix.conf \
    && nix-shell /src/default.nix -A zmk --run true

FROM toolchain AS compile
COPY default.nix glove80.keymap glove80.conf /config/
RUN --network=none nix-build /config --option substitute false -j 2 -o /result

FROM scratch
COPY --from=compile /result/glove80.uf2 /glove80.uf2
