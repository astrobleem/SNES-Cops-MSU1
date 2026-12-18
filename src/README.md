# COPS runtime

* [main.script](main.script) implements the menu, steering and fuel, shooting, retries and stage progression.
* [cp_ui.inc](cp_ui.inc) and [cp_ui_data.65816](cp_ui_data.65816) draw the sprite HUD, the sight and the steering guide.
* [core/input.65816](core/input.65816) reads the gamepad, mouse, Super Scope and blue Justifier.
* [object/msu1/msu1.65816](object/msu1/msu1.65816) streams the movie chapters.
* [game.py](../tools/game.py) generates the scene, event and road tables used by the cartridge code.

See the [build instructions](../README.md) and [controls](../PLAY.txt).
