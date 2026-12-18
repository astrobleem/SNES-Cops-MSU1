.include "src/config/config.inc"

.def INPUT.DEVICE.COUNT 1

.enum 0 export
  INPUT.DEVICE.ID.0 db
  INPUT.DEVICE.ID.MAX ds 0
.ende

.struct input
  press dw
  trigger dw
  mask dw
  old dw
.endst

; One logical pointer. Both ports are sampled once per refresh.
.ramsection "global.input" bank 0 slot 1
  inputBegin ds 0
  inputDevice INSTANCEOF input INPUT.DEVICE.COUNT
  pointerPixelX dw      ; 0..255, relative to the video
  pointerPixelY dw      ; 0..159, relative to the video
  pointerNormX dw       ; 0..100 inclusive
  pointerNormY dw
  pointerTop dw         ; video row 0 in output scanlines
  pointerDevice dw      ; last active control, pad=0 mouse=1 Scope=2 Justifier=3
  mouseDetected dw      ; mouse port 1 or 2, zero if absent
  scopeDetected dw      ; port 2 receiver signature
  scopeFired dw         ; current object tick contains a Scope click
  justifierDetected dw  ; valid 32-bit signature on port 2
  justifierFired dw     ; current object tick contains a blue gun click
  scopeCalibrating dw   ; holding Select with either light gun connected

  ; NMI state, consumed by core.input.consume before the object tick.
  GLOBAL.pendingTrigger dw
  livePointerX dw
  livePointerY dw
  livePointerDevice dw
  clickX dw
  clickY dw
  clickDevice dw
  portOne dw
  portTwo dw
  buttonsNow dw
  padStep dw
  mouseButtons dw
  mouseDeltaX dw
  mouseDeltaY dw
  mouseChord dw
  gunDevice dw          ; port 2 gun, or 0 when disconnected
  justifierReport dw    ; final byte of the 32-bit packet
  ; The guns share the counter latch, calibration and pending shot state.
  scopeLastButtons dw
  scopeRepeat dw
  scopeTrack dw
  scopePending dw
  scopeCalibratePending dw
  scopeOffsetX dw
  scopeOffsetY dw
  scopeBeamX dw
  scopeBeamY dw
  inputEnd ds 0
.ends

.base BSL
