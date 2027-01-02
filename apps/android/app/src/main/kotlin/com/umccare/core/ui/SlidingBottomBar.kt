package com.umccare.core.ui

import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp

data class BottomBarItem(val label: String, val icon: ImageVector)

@Composable
fun SlidingBottomBar(items: List<BottomBarItem>, selectedIndex: Int, onSelect: (Int) -> Unit) {
    if (items.isEmpty()) return
    val indicator = animateFloatAsState(
        selectedIndex.toFloat(), tween(280, easing = FastOutSlowInEasing), label = "navigationIndicator"
    )
    val rtl = LocalLayoutDirection.current == LayoutDirection.Rtl
    Box(Modifier.fillMaxWidth().navigationBarsPadding().padding(horizontal = 12.dp, vertical = 6.dp)) {
        Surface(
            shape = RoundedCornerShape(percent = 50), color = Color.White,
            border = BorderStroke(1.dp, Color(0xFFE2E8F1)), shadowElevation = 3.dp
        ) {
            Row(
                Modifier.fillMaxWidth().height(52.dp).selectableGroup().drawBehind {
                    val slotWidth = size.width / items.size
                    val visualIndex = if (rtl) items.lastIndex - indicator.value else indicator.value
                    val width = minOf(44.dp.toPx(), slotWidth)
                    val height = 36.dp.toPx()
                    drawRoundRect(
                        color = Color(0xFFEFF6FF),
                        topLeft = Offset((visualIndex + .5f) * slotWidth - width / 2, (size.height - height) / 2),
                        size = Size(width, height), cornerRadius = CornerRadius(height / 2)
                    )
                },
                verticalAlignment = Alignment.CenterVertically
            ) {
                items.forEachIndexed { index, item ->
                    val selected = index == selectedIndex
                    val tint by animateColorAsState(
                        if (selected) Color(0xFF1764D5) else Color(0xFF64748B), tween(180), label = "tabTint$index"
                    )
                    Box(
                        Modifier.weight(1f).fillMaxHeight().selectable(selected, role = Role.Tab, onClick = { onSelect(index) }),
                        contentAlignment = Alignment.Center
                    ) {
                        Icon(item.icon, contentDescription = item.label, tint = tint, modifier = Modifier.size(22.dp))
                    }
                }
            }
        }
    }
}
