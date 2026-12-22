# Text input

The loader implements `MessiahEditText` in `loader/src/text_input.c`. As of 2026-12-21,
typing in a game field is still untested. The callback signatures come from client **1.0.55905540** (offsets below are for that
`libGame.so`, not for 1.3.61482375), starting at the exported JNI callbacks and the references to
the class and listener globals they use.
- The engine calls, on `MessiahEditText.getInstance()`: `showInputView(String, int x10)` or
  `showInputViewEx(String, String, int x13)` (`+0x3cb05c0`), `closeInputView()` (`+0x33ae840`), all
  returning a boolean, plus `setParamInt(II)`, `setParamBool(IZ)`,
  `setParamChar(I, String)` and `getKeyboardLeft/Right()I`. Without a handler `showInputView`
  returned false, i.e. "not opened".
- The field answers through `OnTextChanged(String)`, `OnInputFinish(String, boolean)` (true also
  releases the engine's listener, so the field is finished), `OnHeightChanged(float, boolean)` and
  `OnPositionTouched(float, float)`. The last two are not sent.
- The loader keeps the text and calls back from its own thread. Enter and Esc both finish with the
  current text (for Esc this is a choice, not something seen in the Java side).
- Open: what the integers and the `setParam*` ids mean (logged as `text input: ...`), including
  any maximum length; whether the first string is the initial text, as assumed; and whether the
  game draws the text itself or relied on Android's field being on top.

A message-only Win32 window using the loader's window procedure and text queue passed an
isolated test. Sending WM_CHAR for three letters and a UTF-16 surrogate pair, then Backspace,
left the three letters. Enter followed by an autorepeat queued exactly one finish event.
No editing keys reached gameplay.

A second local test ran the callback thread with mock JNI strings and System V callbacks.
All 30 runs delivered five changes in order and one finish with the expected text. A queued
change from a closed field was discarded after reopening. Forcing allocation failure at open
returned false, while forcing it at Enter still delivered the reserved finish event.
The 1.0 emulator run stopped during gate login before a real name field was available.

Run the isolated callback test from the repository root with clang on PATH.

~~~powershell
clang loader/tests/text_input_test.c -luser32 -lgdi32 -o build/text_input_test.exe
.\build\text_input_test.exe
~~~
