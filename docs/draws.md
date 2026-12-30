# Draw results

The Gwynn recording shows a draw of ten followed by a single draw. The same ten-card
result appears twice in the recording. Count it once.

Field 6 in each result is a map. Pair each card added to `Gacha_selectReward` with the
corresponding card added to `Gacha_postReward` in order. For a repeated key, keep its last
replacement. This gives exactly the six entries of the ten-card result and the one entry
of the single result. The single draw also uses a map here, unlike field 1.

Record each replacement before switching decks. The recording crosses a deck boundary,
so inspecting only the final deck would miss earlier pairs. The draw odds and costs stay
the same. See `tools/test_draw_results.py` and the draws section of `port.md`.
