package com.umccare.feature.chat

import com.google.gson.annotations.SerializedName
import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.POST
import retrofit2.http.Path

interface ChatApi {
    @POST("/api/v1/chat/sessions")
    suspend fun create(@Body request: ChatCreate = ChatCreate()): Response<ChatSession>

    @POST("/api/v1/chat/sessions/{id}/messages")
    suspend fun send(@Path("id") id: String, @Body request: ChatTurn): Response<ChatReply>
}

data class ChatCreate(val locale: String = "vi-VN")
data class ChatSession(
    @SerializedName("session_id") val id: String,
    @SerializedName("expires_at") val expiresAt: String,
    @SerializedName("context_version") val version: Long
)
data class ChatTurn(
    val text: String,
    @SerializedName("request_id") val requestId: String,
    @SerializedName("context_version") val version: Long,
    val locale: String = "vi-VN",
    @SerializedName("suggestion_id") val suggestionId: String? = null
)
data class ChatCard(
    @SerializedName("suggestion_id") val suggestionId: String,
    @SerializedName("slot_id") val slotId: String,
    @SerializedName("department_id") val departmentId: String,
    @SerializedName("doctor_id") val doctorId: String,
    @SerializedName("service_id") val serviceId: String,
    @SerializedName("doctor_name") val doctorName: String,
    val facility: String,
    @SerializedName("start_at") val startAt: String,
    val price: Long,
    val reason: String
)
data class ChatReply(
    @SerializedName("session_id") val sessionId: String,
    @SerializedName("context_version") val version: Long,
    val action: String,
    val message: String,
    val cards: List<ChatCard>
)
data class ChatError(val error: ChatErrorDetail?)
data class ChatErrorDetail(val code: String?)
