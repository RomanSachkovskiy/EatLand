package eatland.telegram

import eatland.sdk.apis.DefaultApi
import eatland.sdk.infrastructure.ApiResponse
import eatland.sdk.infrastructure.Success
import eatland.sdk.models.AuthProvider
import eatland.sdk.models.AuthProviders
import eatland.sdk.models.PlanningJobStatus
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import java.io.IOException
import java.net.URI
import java.util.concurrent.TimeUnit

internal enum class ApiFailure { SESSION, FORBIDDEN, MISSING, UNAVAILABLE, INCOMPATIBLE }

internal fun publicFailure(status: Int?): ApiFailure = when (status) {
    401 -> ApiFailure.SESSION
    403 -> ApiFailure.FORBIDDEN
    404 -> ApiFailure.MISSING
    null -> ApiFailure.UNAVAILABLE
    else -> ApiFailure.INCOMPATIBLE
}

internal fun mayOfferSignIn(provider: AuthProvider): Boolean =
    provider.provider == "EMAIL" && provider.availability == "AVAILABLE"

internal fun planningState(job: PlanningJobStatus): String = when (job.state) {
    "QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "CANCELLED" -> job.state
    else -> "UNKNOWN"
}

internal fun opaqueEtag(response: ApiResponse<*>): String? =
    response.headers.entries.firstOrNull { it.key.equals("ETag", ignoreCase = true) }
        ?.value?.singleOrNull()

internal fun publicHttpClient(origin: URI): OkHttpClient {
    val allowed = checkNotNull(publicOrigin(origin.toString())).toString().toHttpUrl()
    return OkHttpClient.Builder()
        .connectTimeout(3, TimeUnit.SECONDS)
        .readTimeout(4, TimeUnit.SECONDS)
        .callTimeout(5, TimeUnit.SECONDS)
        .followRedirects(false)
        .followSslRedirects(false)
        .retryOnConnectionFailure(false)
        .addInterceptor { chain ->
            val request = chain.request()
            val target = request.url
            if (target.scheme != allowed.scheme || target.host != allowed.host || target.port != allowed.port) {
                throw IOException("Unapproved API origin")
            }
            chain.proceed(request)
        }
        .build()
}

internal sealed interface ProviderResult {
    data class Data(val value: AuthProviders) : ProviderResult
    data class Failure(val reason: ApiFailure) : ProviderResult
}

internal class TelegramPublicApi(
    origin: URI,
    private val http: OkHttpClient = publicHttpClient(origin),
) : AutoCloseable {
    private val api = DefaultApi(origin.toString().trimEnd('/'), http)

    fun providers(): ProviderResult = try {
        val response = api.listAuthProvidersWithHttpInfo()
        if (response is Success) {
            val value = response.data
            if (value == null) ProviderResult.Failure(ApiFailure.INCOMPATIBLE) else ProviderResult.Data(value)
        } else {
            ProviderResult.Failure(publicFailure(response.statusCode))
        }
    } catch (_: com.squareup.moshi.JsonDataException) {
        ProviderResult.Failure(ApiFailure.INCOMPATIBLE)
    } catch (_: com.squareup.moshi.JsonEncodingException) {
        ProviderResult.Failure(ApiFailure.INCOMPATIBLE)
    } catch (_: IOException) {
        ProviderResult.Failure(ApiFailure.UNAVAILABLE)
    }

    override fun close() {
        http.dispatcher.executorService.shutdown()
        http.connectionPool.evictAll()
    }
}
