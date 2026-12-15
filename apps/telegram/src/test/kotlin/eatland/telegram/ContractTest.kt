package eatland.telegram

import eatland.sdk.apis.DefaultApi
import eatland.sdk.infrastructure.Success
import eatland.sdk.models.PlanningJobStatus
import okhttp3.Interceptor
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import java.math.BigDecimal
import java.nio.file.Files
import java.nio.file.Path
import java.util.UUID
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertIs
import kotlin.test.assertNull

class ContractTest {
    private val origin = checkNotNull(publicOrigin("https://api.example.test"))

    private fun fixture(name: String): String =
        Files.readString(Path.of(System.getProperty("eatland.contract.fixtures"), name))

    private fun client(status: Int, body: String): TelegramPublicApi {
        val contentType = if (status >= 400) "application/problem+json" else "application/json"
        val http = publicHttpClient(origin).newBuilder().addInterceptor(Interceptor { chain ->
            val request = chain.request()
            assertEquals("/api/v1/auth/providers", request.url.encodedPath)
            assertNull(request.header("Authorization"))
            Response.Builder()
                .request(request)
                .protocol(Protocol.HTTP_1_1)
                .code(status)
                .message("Synthetic response")
                .header("Content-Type", contentType)
                .body(body.toResponseBody(contentType.toMediaType()))
                .build()
        }).build()
        return TelegramPublicApi(origin, http)
    }

    @Test
    fun decodesUnknownProvidersAndNullableReason() {
        client(200, fixture("auth-providers.json")).use { api ->
            val providers = assertIs<ProviderResult.Data>(api.providers()).value.providers
            assertEquals(2, providers.size)
            assertFalse(providers.any(::mayOfferSignIn))
            assertEquals("FUTURE_PROVIDER", providers.last().provider)
            assertEquals("FUTURE_STATE", providers.last().availability)
            assertNull(providers.last().unavailableReason)
        }
    }

    @Test
    fun mapsProblemDetailsToSafeFailures() {
        for ((status, expected) in mapOf(401 to ApiFailure.SESSION, 403 to ApiFailure.FORBIDDEN,
            404 to ApiFailure.MISSING)) {
            val body = """
                {"type":"about:blank","title":"Synthetic failure","status":$status,
                 "code":"SYNTHETIC","requestId":"00000000-0000-4000-8000-000000000001"}
            """.trimIndent()
            client(status, body).use { api ->
                assertEquals(ProviderResult.Failure(expected), api.providers())
            }
        }
        client(200, """{"providers":"incompatible"}""").use { api ->
            assertEquals(ProviderResult.Failure(ApiFailure.INCOMPATIBLE), api.providers())
        }
    }

    @Test
    fun preservesRevisionOpaqueEtagAndSyntheticDecimal() {
        val id = UUID.fromString("00000000-0000-4000-8000-000000000001")
        val tag = "\"opaque-42/value\""
        val http = publicHttpClient(origin).newBuilder().addInterceptor(Interceptor { chain ->
            val request = chain.request()
            assertEquals("/api/v1/products/eatland/planning-jobs/$id", request.url.encodedPath)
            Response.Builder()
                .request(request)
                .protocol(Protocol.HTTP_1_1)
                .code(200)
                .message("Synthetic response")
                .header("Content-Type", "application/json")
                .header("ETag", tag)
                .body(fixture("planning-job.json").toResponseBody("application/json".toMediaType()))
                .build()
        }).build()
        val response = DefaultApi(origin.toString(), http).readPlanningJobStatusWithHttpInfo(id)
        val job = assertIs<PlanningJobStatus>(assertIs<Success<*>>(response).data)
        assertEquals(42L, job.revision)
        assertEquals("UNKNOWN", planningState(job))
        assertEquals(tag, opaqueEtag(response))
        assertEquals("9007199254740993.01", BigDecimal("9007199254740993.01").toPlainString())
    }
}
