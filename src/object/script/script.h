.include "src/config/config.inc"

;defines

.def NumOfHashptr 9




.struct vars
  _tmp ds 16
  currPC	dw	;current exec address in script
  buffFlags db	;flags.
  buffBank db		;bank. unused, just for convenience
  buffA	dw
  buffX	dw
  buffY	dw
  buffStack dw	;used to check for stack trashes
.endst

;zp-vars
.enum 0
  iterator INSTANCEOF iteratorStruct
  script INSTANCEOF scriptStruct
  this INSTANCEOF vars
  hashPtr INSTANCEOF oopObjHash NumOfHashptr
  zpLen ds 0
.ende

.def objBrightness hashPtr+12
.def irq.buffer.x this._tmp
.def irq.buffer.y this._tmp+2


;object class static flags, default properties and zero page
.define CLASS.FLAGS OBJECT.FLAGS.Present
.define CLASS.PROPERTIES OBJECT.PROPERTIES.isScript
.define CLASS.ZP_LENGTH zpLen


.base BSL
.bank 0 slot 0


.ramsection "COPS game state" bank 0 slot 1
cpBegin ds 0
cpState dw
cpChoice dw
cpStage dw
cpScore dw
cpSavedScore dw
cpAmmo dw
cpLives dw
cpDifficulty dw
cpPaused dw
cpFeedback dw
cpFlash dw
cpActive dw
cpButtons dw
cpClock dw
cpFirst dw
cpLast dw
cpLeft dw
cpRight dw
cpTop dw
cpBottom dw
cpRow dw
cpEnd dw
cpNext dw
cpNode dw
cpIndex dw
cpMargin dw
cpWindow dw
cpSteer dw
cpTarget dw
cpFuel dw
cpDanger dw
cpStageStart dw
cpPrevious dw
cpTime dw
cpGas dw
cpPenalty dw
cpTurns dw
cpError dw
cpXError dw
cpYError dw
cpQuality dw
cpTickCount dw
cpFlags dw
cpWheel dw
cpStartChoice dw
cpRetry dw
cpSecond dw
cpRun dw
cpShots dw
cpEventMode dw
cpScene dw
atIdle dw
atX dw
atY dw
atClip dw
cpEndVars ds 0
.ends

.section "scripts"
.accu 16
.index 16

.include "src/main.script"
.include "src/none.script"


.ends
