#!/usr/bin/env python3
"""Turn a clean HackerSM64 v2.3.0 checkout into the 'basic' test hack: six common kinds of change.
usage: apply.py <hackersm64_dir>   (run before make; the texture edit runs after asset extraction, see build.sh)"""
import sys, pathlib, re
D = pathlib.Path(sys.argv[1])
def edit(rel, old, new, count=1, optional=False):
    p = D / rel; s = p.read_text()
    if s.count(old) < 1:
        if optional: print(f'skipped (not in this version): {old[:60]!r}'); return
        sys.exit(f'{rel}: anchor not found: {old[:60]!r}')
    p.write_text(s.replace(old, new, count))

# 1. config flags
edit('include/config/config_movement.h', '// #define BETTER_HANGING', '#define BETTER_HANGING', optional=True)
edit('include/config/config_movement.h', '// #define PREVENT_CAP_LOSS', '#define PREVENT_CAP_LOSS', optional=True)
# 2. physics tweak: higher single jump
edit('src/game/mario.c', 'set_mario_y_vel_based_on_fspeed(m, 42.0f, 0.25f);',
     'set_mario_y_vel_based_on_fspeed(m, 52.0f, 0.25f); // testhack: higher jump')
# 3. new object behavior (spinning, bobbing coin model)
(D / 'src/game/behaviors/test_spinner.inc.c').write_text('''// testhack: a new object
void bhv_test_spinner_loop(void) {
    o->oFaceAngleYaw += 0x800;
    o->oPosY = o->oHomeY + 40.0f * sins(o->oTimer * 0x400);
}
''')
edit('src/game/behavior_actions.c', '#include "behaviors/pole.inc.c"',
     '#include "behaviors/pole.inc.c"\n#include "behaviors/test_spinner.inc.c"')
edit('src/game/behavior_actions.h', 'void bhv_yellow_coin_loop(void);',
     'void bhv_yellow_coin_loop(void);\nvoid bhv_test_spinner_loop(void);')
edit('include/behavior_data.h', 'extern const BehaviorScript bhvYellowCoin[];',
     'extern const BehaviorScript bhvYellowCoin[];\nextern const BehaviorScript bhvTestSpinner[];')
edit('data/behavior_data.c', 'const BehaviorScript bhvYellowCoin[] = {', '''const BehaviorScript bhvTestSpinner[] = {
    BEGIN(OBJ_LIST_DEFAULT),
    OR_INT(oFlags, OBJ_FLAG_UPDATE_GFX_POS_AND_ANGLE),
    SET_HOME(),
    BEGIN_LOOP(),
        CALL_NATIVE(bhv_test_spinner_loop),
    END_LOOP(),
};

const BehaviorScript bhvYellowCoin[] = {''')
# 4. level edit: place the new object and a coin line in Bob-omb Battlefield
edit('levels/bob/script.c', '    OBJECT(/*model*/ MODEL_BOB_CHAIN_CHOMP_GATE,', '''    OBJECT(/*model*/ MODEL_YELLOW_COIN,           /*pos*/ -1200,     0,  6300, /*angle*/ 0, 0, 0,   /*behParam*/ 0x00000000, /*beh*/ bhvTestSpinner),
    OBJECT(/*model*/ MODEL_YELLOW_COIN,           /*pos*/ -1000,     0,  6200, /*angle*/ 0, 0, 0,   /*behParam*/ 0x00000000, /*beh*/ bhvYellowCoin),
    OBJECT(/*model*/ MODEL_YELLOW_COIN,           /*pos*/  -800,     0,  6100, /*angle*/ 0, 0, 0,   /*behParam*/ 0x00000000, /*beh*/ bhvYellowCoin),
    OBJECT(/*model*/ MODEL_BOB_CHAIN_CHOMP_GATE,''')
# 5. dialog text change
edit('text/us/dialogs.h', "Wow! You're smack in the\\n\\\nmiddle of the battlefield.",
     "Welcome to the test hack!\\n\\\nThis jump goes higher.")
print('applied basic test hack (texture recolor runs after asset extraction)')
