package com.umccare.feature.chat

import androidx.compose.ui.geometry.Rect
import org.junit.Assert.*
import org.junit.Test

class ChatPopupPlacementTest {
    @Test fun spansSafeWidthAndOpensAboveOrBelowButtonAtEveryCorner() {
        for (safe in listOf(Rect(8f, 32f, 352f, 740f), Rect(32f, 8f, 748f, 352f), Rect(8f, 32f, 352f, 310f))) {
            for (right in listOf(false, true)) for (bottom in listOf(false, true)) {
                val x = if (right) safe.right - 60 else safe.left + 4
                val y = if (bottom) safe.bottom - 60 else safe.top + 4
                val anchor = Rect(x, y, x + 56, y + 56)
                val result = placeChatPopup(safe, anchor, 1f)
                val body = result.body
                assertTrue(body.left >= safe.left && body.top >= safe.top)
                assertTrue(body.right <= safe.right && body.bottom <= safe.bottom)
                assertFalse(body.overlaps(anchor))
                assertEquals(!bottom, result.opensDown)
                if (result.opensDown) assertTrue(body.top >= anchor.bottom)
                else assertTrue(body.bottom <= anchor.top)
                assertEquals(safe.left, body.left, .01f)
                assertEquals(safe.width, body.width, .01f)
            }
        }
    }

    @Test fun keepsDensityIndependentPositionAndSize() {
        val base = placeChatPopup(Rect(8f, 32f, 352f, 740f), Rect(292f, 36f, 348f, 92f), 1f).body
        val scaled = placeChatPopup(Rect(24f, 96f, 1056f, 2220f), Rect(876f, 108f, 1044f, 276f), 3f).body
        assertEquals(base.left * 3, scaled.left, .01f)
        assertEquals(base.top * 3, scaled.top, .01f)
        assertEquals(base.width * 3, scaled.width, .01f)
        assertEquals(base.height * 3, scaled.height, .01f)
    }

    @Test fun clampsToViewportWhenKeyboardLeavesLittleSpace() {
        val safe = Rect(8f, 32f, 292f, 190f)
        val anchor = Rect(224f, 36f, 280f, 92f)
        val body = placeChatPopup(safe, anchor, 1f).body
        assertTrue(body.left >= safe.left && body.right <= safe.right)
        assertTrue(body.top >= anchor.bottom && body.bottom <= safe.bottom)
        assertFalse(body.overlaps(anchor))
    }
}
