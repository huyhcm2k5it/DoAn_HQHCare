package com.umccare.feature.chat

import androidx.activity.compose.BackHandler
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.animation.Crossfade
import androidx.compose.animation.core.updateTransition
import androidx.compose.animation.core.animateFloat
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material.icons.filled.History
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.TransformOrigin
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.layout.boundsInWindow
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import kotlinx.coroutines.delay
import java.text.NumberFormat
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import java.util.UUID
import kotlin.math.roundToInt
import kotlin.math.sqrt

val LocalAssistant = staticCompositionLocalOf<ChatController?> { null }
private val Brand = Color(0xFF1764D5)

@Composable
fun AssistantHost(
    controller: ChatController,
    onTransfer: (ChatCard) -> String?,
    content: @Composable () -> Unit
) {
    CompositionLocalProvider(LocalAssistant provides controller) {
        Box(Modifier.fillMaxSize()) {
            content()
            if (controller.modalHosts.isEmpty()) AssistantLayer(controller) { card ->
                if (controller.operations.isNotEmpty()) "Thao tác đặt khám đang xử lý. Hãy chờ hoàn tất trước khi chuyển lịch."
                else onTransfer(card)
            }
        }
    }
}

@Composable
private fun AssistantLayer(controller: ChatController, onTransfer: ((ChatCard) -> String?)? = null) {
    val keyboard = LocalSoftwareKeyboardController.current
    val imeVisible = WindowInsets.ime.getBottom(LocalDensity.current) > 0
    var viewport by remember { mutableStateOf(Rect.Zero) }
    var anchor by remember { mutableStateOf<Rect?>(null) }
    val density = LocalDensity.current
    val layoutDirection = LocalLayoutDirection.current
    val safeInsets = WindowInsets.safeDrawing
    val imeInsets = WindowInsets.ime
    val transition = updateTransition(controller.open, label = "assistantPanel")
    val reveal = transition.animateFloat(
        transitionSpec = { tween(if (targetState) 340 else 220, easing = FastOutSlowInEasing) },
        label = "panelReveal"
    ) { if (it) 1f else 0f }
    val visible = transition.currentState || transition.targetState || transition.isRunning
    BackHandler(enabled = visible) {
        if (controller.open) {
            if (imeVisible) keyboard?.hide() else controller.open = false
        }
    }
    BoxWithConstraints(Modifier.fillMaxSize().onGloballyPositioned { viewport = it.boundsInWindow() }) {
        val layerWidth = with(density) { maxWidth.toPx() }
        val layerHeight = with(density) { maxHeight.toPx() }
        val margin = with(density) { 8.dp.toPx() }
        val safeLeft = safeInsets.getLeft(density, layoutDirection).toFloat() + margin
        val safeTop = safeInsets.getTop(density).toFloat() + margin
        val safe = Rect(safeLeft, safeTop,
            (layerWidth - safeInsets.getRight(density, layoutDirection) - margin).coerceAtLeast(safeLeft),
            (layerHeight - maxOf(safeInsets.getBottom(density), imeInsets.getBottom(density)) - margin).coerceAtLeast(safeTop))
        if (visible) {
            val localAnchor = anchor?.translate(-viewport.left, -viewport.top) ?: Rect(safe.left, safe.top, safe.left + 56 * density.density, safe.top + 56 * density.density)
            val placement = placeChatPopup(safe, localAnchor, density.density)
            val frame = placement.body
            Box(Modifier.fillMaxSize().graphicsLayer {
                transformOrigin = TransformOrigin(
                    if (layerWidth > 0) (localAnchor.center.x / layerWidth).coerceIn(0f, 1f) else controller.x,
                    if (layerHeight > 0) (localAnchor.center.y / layerHeight).coerceIn(0f, 1f) else controller.y
                )
                scaleX = .06f + .94f * reveal.value
                scaleY = .06f + .94f * reveal.value
                alpha = reveal.value
            }) {
                Surface(
                    modifier = Modifier.absoluteOffset { IntOffset(frame.left.roundToInt(), frame.top.roundToInt()) }
                        .size(with(density) { frame.width.toDp() }, with(density) { frame.height.toDp() }),
                    shape = RoundedCornerShape(20.dp), shadowElevation = 8.dp,
                    border = BorderStroke(1.dp, Color(0xFFE2E8F1))
                ) {
                    ChatScreen(controller, onTransfer)
                }
                Canvas(Modifier.fillMaxSize()) {
                    val half = 6.dp.toPx()
                    val inset = 26.dp.toPx()
                    val center = Offset(
                        localAnchor.center.x.coerceIn(frame.left + minOf(inset, frame.width / 2), frame.right - minOf(inset, frame.width / 2)),
                        if (placement.opensDown) frame.top else frame.bottom
                    )
                    val vector = localAnchor.center - center
                    val distance = sqrt(vector.x * vector.x + vector.y * vector.y).coerceAtLeast(1f)
                    val radius = minOf(localAnchor.width, localAnchor.height) / 2 - 1.dp.toPx()
                    val tip = localAnchor.center - vector * (radius.coerceAtLeast(0f) / distance)
                    val a = center + Offset(-half, 0f)
                    val b = center + Offset(half, 0f)
                    val fill = Path().apply { moveTo(a.x, a.y); lineTo(tip.x, tip.y); lineTo(b.x, b.y); close() }
                    drawPath(fill, if (center.y - frame.top < 56.dp.toPx()) Color.White else Color(0xFFF5F8FC))
                    val edge = Path().apply { moveTo(a.x, a.y); lineTo(tip.x, tip.y); lineTo(b.x, b.y) }
                    drawPath(edge, Color(0xFFE2E8F1), style = Stroke(1.dp.toPx()))
                }
            }
        }
        Bubble(controller) { anchor = it }
    }
}

@Composable
private fun Bubble(controller: ChatController, onAnchorChanged: (Rect) -> Unit) {
    val keyboard = LocalSoftwareKeyboardController.current
    BoxWithConstraints(Modifier.fillMaxSize().safeDrawingPadding().imePadding().padding(12.dp).padding(bottom = if (controller.modalHosts.isEmpty()) 80.dp else 0.dp)) {
        val density = LocalDensity.current
        val width = with(density) { (maxWidth - 56.dp).toPx().coerceAtLeast(0f) }
        val height = with(density) { (maxHeight - 56.dp).toPx().coerceAtLeast(0f) }
        var dragging by remember { mutableStateOf(false) }
        val animatedX = animateFloatAsState(controller.x, tween(if (dragging) 0 else 320, easing = FastOutSlowInEasing), label = "assistantX")
        val animatedY = animateFloatAsState(controller.y, tween(if (dragging) 0 else 320, easing = FastOutSlowInEasing), label = "assistantY")
        Surface(
            modifier = Modifier.offset {
                IntOffset((width * if (dragging) controller.x else animatedX.value).roundToInt(), (height * if (dragging) controller.y else animatedY.value).roundToInt())
            }
                .size(56.dp)
                .onGloballyPositioned { onAnchorChanged(it.boundsInWindow()) }
                .pointerInput(width, height) {
                    detectDragGestures(
                        onDragStart = {
                            controller.move(animatedX.value, animatedY.value)
                            dragging = true
                        },
                        onDragEnd = { controller.snapToNearestCorner(); dragging = false },
                        onDragCancel = { controller.snapToNearestCorner(); dragging = false }
                    ) { change, drag ->
                        change.consume()
                        controller.move(if (width > 0) controller.x + drag.x / width else 0f, if (height > 0) controller.y + drag.y / height else 0f)
                    }
                }
                .semantics {
                    contentDescription = if (controller.open) "Thu gọn trợ lý HQH Care. Kéo để di chuyển." else "Mở trợ lý HQH Care. Kéo để di chuyển."
                    customActions = listOf(
                        CustomAccessibilityAction("Đưa trợ lý về góc phải dưới") {
                            controller.move(1f, 1f); controller.savePosition(); true
                        }
                    )
                },
            shape = CircleShape, color = Brand, shadowElevation = 8.dp,
            onClick = {
                if (controller.open) keyboard?.hide()
                controller.open = !controller.open
            }
        ) {
            Crossfade(controller.open, modifier = Modifier.fillMaxSize(), animationSpec = tween(150), label = "assistantToggle") { expanded ->
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                if (expanded) {
                    Icon(Icons.Default.Close, contentDescription = null, tint = Color.White, modifier = Modifier.size(28.dp))
                } else {
                Canvas(Modifier.size(36.dp)) {
                    val w = size.width
                    drawCircle(Color(0xFFFFDFC5), w * .25f, Offset(w * .5f, w * .42f))
                    drawArc(Color.White, 190f, 160f, false, Offset(w * .16f, w * .08f), Size(w * .68f, w * .65f), style = Stroke(w * .07f, cap = StrokeCap.Round))
                    drawCircle(Brand, w * .026f, Offset(w * .42f, w * .42f))
                    drawCircle(Brand, w * .026f, Offset(w * .58f, w * .42f))
                    drawArc(Brand, 15f, 150f, false, Offset(w * .41f, w * .47f), Size(w * .18f, w * .10f), style = Stroke(w * .025f))
                    drawArc(Color.White, 180f, 180f, true, Offset(w * .18f, w * .72f), Size(w * .64f, w * .48f))
                    drawLine(Color.White, Offset(w * .8f, w * .42f), Offset(w * .8f, w * .6f), w * .07f, StrokeCap.Round)
                    drawLine(Color.White, Offset(w * .8f, w * .6f), Offset(w * .64f, w * .6f), w * .05f, StrokeCap.Round)
                }
                }
            }
            }
        }
    }
}

@Composable
fun AssistantOperation(active: Boolean) {
    val controller = LocalAssistant.current
    val id = remember { UUID.randomUUID().toString() }
    DisposableEffect(controller, active) {
        if (active) controller?.operations?.add(id)
        onDispose { controller?.operations?.remove(id) }
    }
}

@Composable
private fun ChatScreen(controller: ChatController, onTransfer: ((ChatCard) -> String?)?) {
    val keyboard = LocalSoftwareKeyboardController.current
    val listState = rememberLazyListState()
    var now by remember { mutableLongStateOf(Instant.now().epochSecond) }
    var transferError by remember(controller.activeConversationId) { mutableStateOf<String?>(null) }
    var askDelete by remember { mutableStateOf(false) }
    var showHistory by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) { while (true) { now = Instant.now().epochSecond; delay(1000) } }
    LaunchedEffect(controller.activeConversationId, controller.messages.size, controller.busy) {
        if (controller.messages.isNotEmpty()) listState.animateScrollToItem(controller.messages.lastIndex + if (controller.busy) 1 else 0)
    }
    Surface(Modifier.fillMaxSize(), color = Color(0xFFF5F8FC)) {
        Column(Modifier.fillMaxSize()) {
            Row(Modifier.fillMaxWidth().background(Color.White)
                .heightIn(min = 56.dp).padding(start = 12.dp, end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Trợ lý HQH Care", style = MaterialTheme.typography.titleSmall, color = Brand, maxLines = 1, overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis)
                }
                IconButton(onClick = { keyboard?.hide(); showHistory = !showHistory }) { Icon(if (showHistory) Icons.AutoMirrored.Filled.ArrowBack else Icons.Default.History, if (showHistory) "Quay lại hội thoại" else "Lịch sử hội thoại") }
                IconButton(onClick = { controller.newConversation(); showHistory = false }) { Icon(Icons.Default.Add, "Cuộc trò chuyện mới") }
            }
            if (showHistory) {
                ConversationHistory(controller, onDelete = { showHistory = false; askDelete = true }) { id ->
                    controller.switchConversation(id)
                    showHistory = false
                }
            } else {
            if (!controller.persistent) Text("Không mở được kho mã hóa. Lịch sử chỉ được giữ trong lần mở này.", Modifier.padding(12.dp))
            if (askDelete) {
                Text("Xóa tất cả phiên trên thiết bị của tài khoản này? Dữ liệu trên máy chủ vẫn giữ theo chính sách hệ thống.", Modifier.padding(12.dp))
                Row { TextButton(onClick = { controller.newConversation(clear = true); askDelete = false }) { Text("Xóa trên thiết bị") }; TextButton(onClick = { askDelete = false }) { Text("Hủy") } }
            }
            LazyColumn(Modifier.weight(1f).fillMaxWidth(), state = listState, contentPadding = PaddingValues(12.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            if (controller.messages.isEmpty()) item(key = "welcome") {
                Column(Modifier.padding(20.dp)) {
                    Text("Mình có thể giúp gì cho bạn?", style = MaterialTheme.typography.titleMedium)
                    Text("Hỏi về thủ tục, dịch vụ hoặc tìm giờ khám phù hợp.", Modifier.padding(vertical = 8.dp))
                    TextButton(onClick = { controller.send("Mình muốn tìm lịch khám mắt gần nhất") }) { Text("Tìm lịch khám mắt") }
                }
            }
                items(controller.messages, key = { it.id }) { message ->
                    Column(Modifier.fillMaxWidth(), horizontalAlignment = if (message.fromUser) Alignment.End else Alignment.Start) {
                        Surface(shape = RoundedCornerShape(16.dp), color = if (message.fromUser) Brand else Color.White, modifier = Modifier.widthIn(max = 440.dp)) {
                            Text(message.text, Modifier.padding(14.dp), color = if (message.fromUser) Color.White else Color(0xFF16324F))
                        }
                        message.cards.forEach { card ->
                            val enabled = now < message.validUntil && controller.canUse(message, card)
                            OutlinedCard(Modifier.fillMaxWidth().padding(top = 8.dp)) {
                                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                    Text(formatChatTime(card.startAt), style = MaterialTheme.typography.titleMedium)
                                    Text(card.doctorName)
                                    Text(card.facility)
                                    Text(NumberFormat.getCurrencyInstance(Locale("vi", "VN")).format(card.price))
                                    Text(if (enabled) "Chưa giữ chỗ" else "Lịch đã lưu để tham khảo. Hãy tra lại trước khi chọn.", style = MaterialTheme.typography.labelSmall)
                                    Button(enabled = enabled, onClick = {
                                        if (message.action == "HANDOFF") controller.transfer = card
                                        else controller.send("Chọn lịch số ${message.cards.indexOf(card) + 1}", card)
                                    }) { Text(if (message.action == "HANDOFF") "Tiếp tục đặt khám" else if (message.action == "ASK_CONFIRMATION") "Xác nhận lịch này" else "Chọn lịch") }
                                }
                            }
                        }
                    }
                }
                if (controller.busy) item(key = "assistant-waiting") {
                    WaitingMessage(chatWaitingLabel(controller.pending, controller.messages.lastOrNull { !it.fromUser }?.action))
                }
            }
            controller.transfer?.let { card ->
                Text("Chuyển sang đặt khám lúc ${formatChatTime(card.startAt)}?", Modifier.padding(horizontal = 12.dp))
                transferError?.let { Text(it, Modifier.padding(12.dp), color = MaterialTheme.colorScheme.error) }
                Row {
                    TextButton(onClick = {
                        val message = controller.messages.lastOrNull { it.action == "HANDOFF" && it.cards.contains(card) }
                        transferError = when {
                            message == null || !controller.canUse(message, card) -> "Lịch đã hết hiệu lực. Hãy tìm lại lịch."
                            onTransfer == null -> "Hãy thu gọn trợ lý và đóng hộp thoại hoặc hoàn tất thanh toán hiện tại trước khi chuyển lịch."
                            else -> onTransfer(card)
                        }
                        if (transferError == null) { controller.transfer = null; controller.open = false }
                    }) { Text("Tiếp tục") }
                    TextButton(onClick = { controller.transfer = null; transferError = null }) { Text("Ở lại") }
                }
            }
            controller.error?.let { Text(it, Modifier.padding(horizontal = 12.dp), color = MaterialTheme.colorScheme.error) }
            if (controller.pending != null && !controller.busy) TextButton(onClick = { controller.retry() }) { Text("Thử lại tin vừa gửi") }
            CompactChatComposer(controller)
            }
        }
    }
}

@Composable
private fun CompactChatComposer(controller: ChatController) {
    var focused by remember { mutableStateOf(false) }
    val enabled = !controller.busy && controller.pending == null
    Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 6.dp), verticalAlignment = Alignment.Bottom) {
        BasicTextField(
            value = controller.draft,
            onValueChange = { if (it.length <= 2000) controller.draft = it },
            modifier = Modifier.weight(1f).heightIn(min = 48.dp)
                .onFocusChanged { focused = it.isFocused }
                .semantics { contentDescription = "Nhập câu hỏi" },
            enabled = enabled,
            maxLines = 3,
            textStyle = MaterialTheme.typography.bodyMedium.copy(color = Color(0xFF16324F), lineHeight = 20.sp),
            cursorBrush = SolidColor(Brand),
            decorationBox = { inner ->
                Box(Modifier.fillMaxWidth().padding(vertical = 2.dp)) {
                    Surface(
                        shape = RoundedCornerShape(22.dp), color = Color.White,
                        border = BorderStroke(if (focused) 1.5.dp else 1.dp, if (focused) Brand else Color(0xFFD6DFEB))
                    ) {
                        Box(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp), contentAlignment = Alignment.CenterStart) {
                            if (controller.draft.isEmpty()) Text("Nhập câu hỏi…", color = Color(0xFF64748B), style = MaterialTheme.typography.bodyMedium)
                            inner()
                        }
                    }
                }
            }
        )
        IconButton(enabled = enabled && controller.draft.isNotBlank(), onClick = { controller.send() }) {
            Icon(Icons.AutoMirrored.Filled.Send, "Gửi câu hỏi", tint = if (enabled && controller.draft.isNotBlank()) Brand else Color(0xFF94A3B8), modifier = Modifier.size(22.dp))
        }
    }
}

@Composable
private fun ConversationHistory(controller: ChatController, onDelete: () -> Unit, onSelect: (String) -> Unit) {
    LazyColumn(Modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item { Text("Lịch sử hội thoại", style = MaterialTheme.typography.titleLarge) }
        item { Text("Giữ tối đa 3 phiên gần nhất trên thiết bị. Khi tạo phiên thứ tư, phiên cũ nhất sẽ được bỏ khỏi danh sách.", style = MaterialTheme.typography.bodySmall) }
        items(controller.conversations, key = { it.id }) { conversation ->
            OutlinedCard(onClick = { onSelect(conversation.id) }, modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(conversation.title, style = MaterialTheme.typography.titleSmall)
                    Text(formatChatTime(Instant.ofEpochMilli(conversation.createdAt).toString()), style = MaterialTheme.typography.bodySmall)
                    Text(if (conversation.id == controller.activeConversationId) "Đang mở" else "${conversation.messages.size} tin nhắn · Nhấn để xem", color = Brand, style = MaterialTheme.typography.labelMedium)
                }
            }
        }
        item { TextButton(onClick = onDelete) { Icon(Icons.Default.DeleteOutline, contentDescription = null); Text("Xóa lịch sử trên máy") } }
    }
}

@Composable
private fun WaitingMessage(label: String) {
    var dots by remember { mutableIntStateOf(1) }
    LaunchedEffect(Unit) {
        while (true) { delay(450); dots = dots % 3 + 1 }
    }
    Surface(shape = RoundedCornerShape(16.dp), color = Color.White) {
        Row(
            Modifier.padding(horizontal = 16.dp, vertical = 14.dp)
                .clearAndSetSemantics { contentDescription = "$label…"; liveRegion = LiveRegionMode.Polite },
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(label, modifier = Modifier.weight(1f), color = Brand, style = MaterialTheme.typography.bodyMedium)
            Text(".".repeat(dots), Modifier.width(24.dp), color = Brand)
        }
    }
}

fun formatChatTime(value: String): String = runCatching {
    Instant.parse(value).atZone(ZoneId.of("Asia/Ho_Chi_Minh")).format(DateTimeFormatter.ofPattern("HH:mm · dd/MM/yyyy"))
}.getOrDefault(value)

/** Each dialog owns the overlay in its own window. The root host stays composed. */
@Composable
fun AssistantDialog(
    onDismissRequest: () -> Unit,
    properties: DialogProperties = DialogProperties(),
    content: @Composable () -> Unit
) {
    val controller = LocalAssistant.current
    val id = remember { UUID.randomUUID().toString() }
    DisposableEffect(controller) {
        controller?.modalHosts?.add(id)
        onDispose { controller?.modalHosts?.remove(id) }
    }
    Dialog(onDismissRequest = {
        if (controller?.open == true) controller.open = false else onDismissRequest()
    }, properties = DialogProperties(
        dismissOnBackPress = properties.dismissOnBackPress,
        dismissOnClickOutside = properties.dismissOnClickOutside,
        securePolicy = properties.securePolicy,
        usePlatformDefaultWidth = false,
        decorFitsSystemWindows = properties.decorFitsSystemWindows
    )) {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            // Full-window container allows the bubble to move outside the dialog card.
            Box(Modifier.fillMaxSize().clickable(enabled = properties.dismissOnClickOutside && controller?.open != true, onClick = onDismissRequest))
            content()
            if (controller != null && controller.modalHosts.lastOrNull() == id) AssistantLayer(controller)
        }
    }
}

@Composable
@OptIn(ExperimentalLayoutApi::class)
fun AssistantAlertDialog(
    onDismissRequest: () -> Unit,
    confirmButton: @Composable () -> Unit,
    dismissButton: (@Composable () -> Unit)? = null,
    title: (@Composable () -> Unit)? = null,
    text: (@Composable () -> Unit)? = null,
    containerColor: Color = MaterialTheme.colorScheme.surface,
    modifier: Modifier = Modifier
) {
    AssistantDialog(onDismissRequest) {
        BoxWithConstraints(Modifier.fillMaxSize().safeDrawingPadding().imePadding().padding(24.dp), contentAlignment = Alignment.Center) {
            Surface(modifier.widthIn(max = 560.dp).fillMaxWidth().heightIn(max = maxHeight), shape = RoundedCornerShape(28.dp), color = containerColor) {
                Column(Modifier.padding(24.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
                    title?.invoke()
                    if (text != null) Box(Modifier.weight(1f, fill = false)) { text() }
                    FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.End), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        dismissButton?.invoke()
                        confirmButton()
                    }
                }
            }
        }
    }
}

@Composable
fun AssistantDatePickerDialog(
    onDismissRequest: () -> Unit,
    confirmButton: @Composable () -> Unit,
    dismissButton: (@Composable () -> Unit)? = null,
    content: @Composable ColumnScope.() -> Unit
) {
    AssistantDialog(onDismissRequest) {
        Surface(Modifier.padding(12.dp).widthIn(max = 380.dp), shape = RoundedCornerShape(28.dp)) {
            Column { content(); Row(Modifier.align(Alignment.End)) { dismissButton?.invoke(); confirmButton() } }
        }
    }
}
