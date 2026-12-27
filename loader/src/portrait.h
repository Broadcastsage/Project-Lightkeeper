#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

// Whether a BC7 image of this size can be one that Osiris' portrait goes into, and the bytes of its picture. 0 without the player's file.
size_t portrait_bytes(uint32_t w, uint32_t h);
// If px holds one of them, puts his portrait there and returns true.
bool portrait_draw(uint8_t *px, uint32_t w, uint32_t h);
