; COPS uses all eight BG palettes for the movie. The pointer and
; HUD live entirely in OBJ RAM instead. Initialize once after NEW Msu1.
.include "build/cp-ui/layout.inc"

cp.ui.init:
  php
  rep #$31
  stz.w cp.ui.mode
  stz.w cp.ui.scoreCache
  ldx.w #CPUI.SIZE-2
-   lda.l cp.ui.oam,x
    sta.w GLOBAL.oamBuffer,x
    dex
    dex
    bpl -

  sep #$20
  ; core.oam.clearAll fills the upload flag with the same byte as the
  ; entries. Don't let core.oam.play wipe our persistent layout on tick 1.
  stz.w GLOBAL.oamUploadFlag
  stz.w GLOBAL.oamClearFlag
  lda #OBJSEL_BASE_C000 | OBJSEL_SPRITES_8X8_16X16
  sta.w ObjSel
  lda.w MainScreen
  ora #T_OBJ_ENABLE
  sta.w MainScreen

  ; Both MSU pattern tables end before $c000. Upload the tile atlas and
  ; four color variants using the same forced-blank DMA queue as the video.
  tsx
  lda #DMA_TRANSFER.VRAM
  pha
  pea cp.ui.tiles
  lda #:cp.ui.tiles
  pha
  pea $c000
  pea cp.ui.tiles.end-cp.ui.tiles
  jsr core.dma.registerTransfer
  txs

  lda #DMA_TRANSFER.CGRAM
  pha
  pea cp.ui.colors
  lda #:cp.ui.colors
  pha
  pea $0100
  pea cp.ui.colors.end-cp.ui.colors
  jsr core.dma.registerTransfer
  txs

  ; Initialize all 128 Y positions and both size/X bits per OBJ. Subsequent
  ; frames change the low table only, leaving unused objects off screen.
  lda #DMA_TRANSFER.OAM
  pha
  pea cp.ui.oam
  lda #:cp.ui.oam
  pha
  pea 0
  pea cp.ui.oam.end-cp.ui.oam
  jsr core.dma.registerTransfer
  txs
  plp
  rts

cp.ui.draw:
  php
  rep #$31
  jsr cp.ui.layout
  sep #$20
  jsr cp.ui.status
  jsr cp.ui.pointer
  jsr cp.ui.pause
  jsr cp.ui.guide
  lda.w cp.ui.mode
  beq cp.ui.upload
  jsr cp.ui.values
  lda.w cp.ui.mode
  cmp #3
  beq cp.ui.upload
  cmp #1
  bne +
    jsr cp.ui.drive
    bra cp.ui.upload
+ jsr cp.ui.shoot

cp.ui.upload:
  tsx
  lda #DMA_TRANSFER.OAM
  pha
  pea GLOBAL.oamBuffer
  lda #RAM
  pha
  pea 0
  pea CPUI.SIZE
  jsr core.dma.registerTransfer
  txs
  plp
  rts

; Dashboard objects sit entirely above the video. Scanlines below the
; picture are reserved for the two MSU frame transfers. Switch layouts
; once per mode change. Low OAM outside the dashboard stays intact.
cp.ui.layout:
  .ACCU 16
  lda.w cpState
  cmp #3
  bcc ++
  cmp #5
  bcs +
  lda #3
  bra ++
+ lda #0
++ cmp.w cp.ui.mode
  bne +
    rts
+ sta.w cp.ui.mode
  stz.w cp.ui.scoreCache
  ldx #CPUI.SIZE-CPUI.DASH-2
  cmp #3
  beq cp.ui.loadResult
  cmp #1
  beq cp.ui.loadDrive
  bcs cp.ui.loadShoot
  sep #$20
  lda #239
  ldx #CPUI.DASH+1
- sta.w GLOBAL.oamBuffer,x
  inx
  inx
  inx
  inx
  cpx #CPUI.SIZE
  bcc -
  rep #$20
  rts
cp.ui.loadResult:
  .ACCU 16
- lda.l cp.ui.resultLayout,x
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.DASH,x
  dex
  dex
  bpl -
  rts
cp.ui.loadDrive:
  .ACCU 16
- lda.l cp.ui.driveLayout,x
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.DASH,x
  dex
  dex
  bpl -
  rts
cp.ui.loadShoot:
- lda.l cp.ui.shootLayout,x
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.DASH,x
  dex
  dex
  bpl -
  rts

; The active window is set by the hit test. The HUD can never change
; an input or consume ammunition. Status and reticle share feedback.
cp.ui.status:
  .ACCU 8
  ldx #0
  lda.w scopeCalibrating
  beq +
    ldx #7
    bra cp.ui.setStatus
+ lda.w cp.ui.mode
  cmp #2
  bne cp.ui.setStatus
  lda.w cpFlash
  beq +
    ldx.w cpFeedback
    cpx #6
    bcc cp.ui.setStatus
    ldx #0
+ lda.w cpAmmo
  bne +
    ldx #5
    bra cp.ui.setStatus
+ lda.w cpActive
  beq cp.ui.setStatus
    ldx #6
cp.ui.setStatus:
  lda.l cp.ui.flags,x
  sta.w cp.ui.reticleFlags
  lda.w cp.ui.mode
  cmp #2
  bne cp.ui.statusDone
  lda.l cp.ui.labels,x
  ldx #0
- sta.w GLOBAL.oamBuffer&$ffff+CPUI.STATUS+2,x
  inc a
  inx
  inx
  inx
  inx
  cpx #32
  bcc -
cp.ui.statusDone:
  rts
cp.ui.labels:
  .db CPUI.WATCH, CPUI.HIT, CPUI.MISS, CPUI.RELOAD
  .db CPUI.DAMAGE, CPUI.EMPTY, CPUI.FIRE, CPUI.AIM
cp.ui.flags:
  .db $30, $32, $36, $30, $36, $36, $34, $34
cp.ui.names:
  .db CPUI.PAD, CPUI.MOUSE, CPUI.SCOPE, CPUI.JUSTIFIER

; The center pip is at (7,7) in the 16x16 sprite. Pick the negative-X
; alias at the left edge instead of clamping the sprite away from the aim.
cp.ui.pointer:
  lda #239
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.CURSOR+1
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.EDGE+1
  lda.w atClip
  beq +
    rts
+ lda.w scopeCalibrating
  beq +
    lda #128-7
    sta.w GLOBAL.oamBuffer&$ffff+CPUI.CURSOR
    lda.w pointerTop
    clc
    adc #80-7
    sta.w GLOBAL.oamBuffer&$ffff+CPUI.CURSOR+1
    lda #4
    sta.w GLOBAL.oamBuffer&$ffff+CPUI.CURSOR+2
    lda #$30
    sta.w GLOBAL.oamBuffer&$ffff+CPUI.CURSOR+3
    rts
+ lda.w cpState
  cmp #2
  beq +
  ; Only pointing devices use screen coordinates on the menu.
  ; Result cards accept a trigger anywhere and have no pointer.
  lda.w cpState
  bne cp.ui.noPointer
  lda.w pointerDevice
  beq cp.ui.noPointer
+ lda.w cpPaused
  bne cp.ui.noPointer
  ldx #CPUI.CURSOR
  lda.w pointerPixelX
  sec
  sbc #7
  bcs +
    ldx #CPUI.EDGE
+ sta.w GLOBAL.oamBuffer,x
  lda.w pointerPixelY
  clc
  adc.w pointerTop
  sec
  sbc #7
  sta.w GLOBAL.oamBuffer&$ffff+1,x
  stz.w GLOBAL.oamBuffer&$ffff+2,x
  lda.w cp.ui.reticleFlags
  sta.w GLOBAL.oamBuffer&$ffff+3,x
cp.ui.noPointer:
  rts

; In Assist mode outline only a currently live shooting target. Use the
; exact integer percentage boundaries from the pointer conversion.
cp.ui.guide:
  lda.w cp.ui.mode
  cmp #2
  bne cp.ui.hideGuide
  lda.w cpDifficulty
  cmp #1
  bne cp.ui.hideGuide
  lda.w cpPaused
  ora.w scopeCalibrating
  bne cp.ui.hideGuide
  lda.w cpActive
  bne cp.ui.showGuide
cp.ui.hideGuide:
  sep #$20
  lda #239
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+1
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+5
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+9
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+13
  rts
cp.ui.showGuide:
  sep #$20
  ldx.w cpLeft
  lda.l cp.ui.guideX,x
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+8
  ldx.w cpRight
  lda.l cp.ui.guideX+1,x
  sec
  sbc #8
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+4
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+12
  ldx.w cpTop
  lda.l cp.ui.guideY,x
  clc
  adc.w pointerTop
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+1
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+5
  ldx.w cpBottom
  lda.l cp.ui.guideY+1,x
  clc
  adc.w pointerTop
  sec
  sbc #8
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+9
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+13

  ; Flip one tile to produce four gold corners.
  lda #$34
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+3
  eor #$40
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+7
  eor #$c0
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+11
  eor #$40
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+15
  rts

cp.ui.pause:
  lda #239
  ldx.w cpPaused
  beq +
    ldx.w scopeCalibrating
    bne +
    lda.w pointerTop
    clc
    adc #76
+ ldx #0
-   sta.w GLOBAL.oamBuffer&$ffff+CPUI.PAUSE+1,x
    inx
    inx
    inx
    inx
    cpx #32
    bcc -
  rts

cp.ui.drive:
  ; The player needle is always visible. The target is suppressed
  ; during a pre-roll so players do not steer against a parked car.
  ldx.w cpSteer
  lda.l cp.ui.needleX,x
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.WHEEL
  lda #239
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.TARGET+1
  lda #CPUI.READY
  ldx.w cpActive
  beq cp.ui.caption
  ldx.w cpTarget
  lda.l cp.ui.needleX,x
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.TARGET
  lda #16
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.TARGET+1
  lda #CPUI.STEER
  ldx.w cpFlash
  beq cp.ui.caption
  ldx.w cpFeedback
  cpx #4
  bne cp.ui.caption
  lda #CPUI.CRASH
cp.ui.caption:
  ldx #0
- sta.w GLOBAL.oamBuffer&$ffff+CPUI.DIRECTION+2,x
  inc a
  inx
  inx
  inx
  inx
  cpx #20
  bcc -
  ldx.w cpFuel
  cpx #101
  bcc +
    ldx #100
+ lda.l cp.ui.segments,x
  rep #$20
  and #$ff
  tay
  sep #$20
  ldx #0
- lda #CPUI.TANK_OFF
  cpy #0
  beq +
    inc a
    dey
+ sta.w GLOBAL.oamBuffer&$ffff+CPUI.FUEL_BAR+2,x
  ; Reserve is red, the next three bars amber and the rest green.
  lda #$36
  cpx #8
  bcc +
  lda #$34
  cpx #20
  bcc +
  lda #$32
+ sta.w GLOBAL.oamBuffer&$ffff+CPUI.FUEL_BAR+3,x
  inx
  inx
  inx
  inx
  cpx #40
  bcc -
  rts

cp.ui.shoot:
  ldx.w pointerDevice
  lda.l cp.ui.names,x
  ldx #0
- sta.w GLOBAL.oamBuffer&$ffff+CPUI.DEVICE+2,x
  inc a
  inx
  inx
  inx
  inx
  cpx #32
  bcc -
  ldy.w cpAmmo
  ldx #0
- lda #CPUI.ROUND_OFF
  cpy #0
  beq +
    inc a
    dey
+ sta.w GLOBAL.oamBuffer&$ffff+CPUI.AMMO+2,x
  inx
  inx
  inx
  inx
  cpx #24
  bcc -
  rts

cp.ui.values:
  ldy.w cpLives
  ldx #0
- lda #CPUI.LAMP_OFF
  cpy #0
  beq +
    inc a
    dey
+ sta.w GLOBAL.oamBuffer&$ffff+CPUI.LIVES+2,x
  inx
  inx
  inx
  inx
  cpx #12
  bcc -

  ; Recompute the five score digits only when the score changes. Avoid the
  ; hardware divider, which the input path can use during the interrupt.
  rep #$31
  lda.w cpScore
  cmp.w cp.ui.scoreCache
  beq cp.ui.sameScore
  sta.w cp.ui.scoreCache
  ldx #0
cp.ui.digit:
  ldy #CPUI.DIGIT0
-   cmp.l cp.ui.places,x
    bcc +
    sbc.l cp.ui.places,x
    iny
    bra -
+ pha
  tya
  sep #$20
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.SCORE+2,x
  rep #$31
  pla
  inx
  inx
  inx
  inx
  cpx #20
  bcc cp.ui.digit
cp.ui.sameScore:
  sep #$20
  rts
cp.ui.places:
  .dw 10000, 0, 1000, 0, 100, 0, 10, 0, 1, 0

.ACCU 16
.INDEX 16
