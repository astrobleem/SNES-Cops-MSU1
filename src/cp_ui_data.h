.include "src/config/config.inc"

.ramsection "COPS OBJ state" bank 0 slot 1
  cp.ui.scoreCache dw
  cp.ui.mode dw
  cp.ui.reticleFlags db
.ends

.base BSL
.bank 0 slot 0
