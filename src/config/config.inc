.ifndef CONFIG_INC
.define CONFIG_INC

.MEMORYMAP
DEFAULTSLOT 0
SLOTSIZE $10000
SLOT 0 $0000	;rom

SLOTSIZE $10000-$2000
SLOT 1 $7e2000	;ram in bank $7e

SLOTSIZE $2000
SLOT 2 16	;zero-page ram. 16=debug value to check if all routines relocate properly
.ENDME

.ROMBANKSIZE $10000    ; Every ROM bank is 64 KBytes in size, also necessary.
.ROMBANKS 16           ; 8Mbits -- Tells WLA that you want to use 16 ROM banks.


; WLA requires the same ROM and checksum settings in every 65816 object.
.HIROM
.FASTROM
.COMPUTESNESCHECKSUM

.EMPTYFILL 0


;kernel defines:
;bank defines
.def BSL		$c0
.def ROM		$c0
.def RAM		$7e
.def RAM2		RAM+1
.def REGS		$00

.def BANK0_LOROM		$8000

;header defines
.def SNESHEADER.TITLE $ffc0


.include "src/config/globals.inc"

.endif
