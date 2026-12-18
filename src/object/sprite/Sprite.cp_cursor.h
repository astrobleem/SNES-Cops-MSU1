.ifndef SPRITE_CP_CURSOR_H
.define SPRITE_CP_CURSOR_H

.include "src/object/sprite/abstract.Sprite.h"

.redefine CLASS.ZP_LENGTH zpLen
.redefine CLASS.FLAGS OBJECT.FLAGS.Present
.redefine CLASS.PROPERTIES (OBJECT.PROPERTIES.isSprite | OBJECT.PROPERTIES.isHud)
.redefine CLASS.IMPLEMENTS interface.dimension

.endif
