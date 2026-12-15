package eatland.telegram

import okhttp3.Request
import java.io.IOException
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertNull

class ConfigurationTest {
    @Test
    fun acceptsAnOptionalHttpsOrigin() {
        assertNull(publicOrigin(null))
        assertEquals("api.example.test", publicOrigin("https://api.example.test")?.host)
    }

    @Test
    fun rejectsOriginsWithCredentialsOrPaths() {
        for (invalid in listOf(
            "http://api.example.test",
            "https://sample@api.example.test",
            "https://api.example.test/path",
            "https://api.example.test/?token=sample",
        )) {
            assertFailsWith<IllegalArgumentException> { publicOrigin(invalid) }
        }
    }

    @Test
    fun usesABoundedConnectionAndNoRedirects() {
        val client = publicHttpClient(checkNotNull(publicOrigin("https://api.example.test")))
        assertEquals(3000, client.connectTimeoutMillis)
        assertEquals(5000, client.callTimeoutMillis)
        assertEquals(false, client.followRedirects)
        assertEquals(false, client.followSslRedirects)
    }

    @Test
    fun rejectsCrossOriginBeforeSendingAnyRequest() {
        val origin = checkNotNull(publicOrigin("https://api.example.test"))
        val client = publicHttpClient(origin).newBuilder()
            .addInterceptor { error("Cross-origin request must not reach transport") }
            .build()
        val request = Request.Builder()
            .url("https://other.example.test/api/v1/me")
            .build()
        assertFailsWith<IOException> { client.newCall(request).execute() }
    }
}
