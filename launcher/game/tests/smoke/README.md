# Smoke-test game

A hand-written stand-in for recompiler output, in the shape N64Recomp and RSPRecomp produce. It contains no game
code. CI builds it against each platform's installed core to check that a game links: the runtime functions generated
code calls, the TLB table (data imported from the core), function lookup, and `dmem`, which recompiled audio microcode
reads. It is linked, not run (running needs a GPU and a real game).

    python launcher/game/tests/smoke/make_rom.py <build>/smoke.z64
    cmake -S launcher/game -B <build> -DCMAKE_PREFIX_PATH=<core> -DHACKRECOMP_GAME_DIR=launcher/game/tests/smoke \
        -DHACKRECOMP_ROM=<build>/smoke.z64 -DHACKRECOMP_GAME_ID=smoke-test
