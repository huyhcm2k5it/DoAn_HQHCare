package com.umccare.feature.chat

import androidx.compose.runtime.*
import androidx.compose.ui.platform.LocalContext
import com.umccare.BuildConfig
import com.umccare.core.session.SessionManager

@Composable
fun PatientAssistant(
    enabled: Boolean,
    sessionManager: SessionManager,
    api: ChatApi,
    onTransfer: (ChatCard) -> String?,
    content: @Composable () -> Unit
) {
    val owner = sessionManager.getUserId()
    if (enabled && !owner.isNullOrBlank()) {
        val context = LocalContext.current
        val scope = rememberCoroutineScope()
        val storage = remember(owner) {
            runCatching<ChatStore> { EncryptedChatStore(context, "${BuildConfig.GATEWAY_URL}|$owner") }
                .getOrElse { MemoryChatStore() }
        }
        val controller = remember(owner) {
            ChatController(api, storage, scope, { sessionManager.isPatientSession() && sessionManager.getUserId() == owner }, storage !is MemoryChatStore)
        }
        DisposableEffect(controller) { onDispose { controller.dispose() } }
        AssistantHost(controller, onTransfer, content)
    } else content()
}
