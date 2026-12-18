.include "src/config/config.inc"
.base BSL
.bank 14 slot 0
.org 0
.section "COPS routes" force
  .db "COPSROM1"
cpStages:
  .incbin "build/stages.bin"
cpNodes:
  .incbin "build/nodes.bin"
cpEvents:
  .incbin "build/events.bin"
cpRoad:
  .incbin "build/road.bin"
.ends
