package com.umccare.feature.chat

import androidx.compose.ui.geometry.Rect

data class ChatPopupPlacement(val body: Rect, val opensDown: Boolean)

/** Coordinates share the assistant layer's local pixel space. */
fun placeChatPopup(safe: Rect, anchor: Rect, density: Float): ChatPopupPlacement {
    val gap = 2f * density
    val down = anchor.center.y <= safe.center.y
    val top = if (down) (anchor.bottom + gap).coerceIn(safe.top, safe.bottom) else safe.top
    val bottom = if (down) safe.bottom else (anchor.top - gap).coerceIn(safe.top, safe.bottom)
    return ChatPopupPlacement(Rect(safe.left, top, safe.right, bottom), down)
}
