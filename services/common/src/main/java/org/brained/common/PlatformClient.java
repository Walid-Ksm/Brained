package org.brained.common;

import java.time.Duration;
import java.util.Map;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientResponseException;

public class PlatformClient {
    private final RestClient client;

    public PlatformClient(String base, Duration timeout) {
        var requests = new SimpleClientHttpRequestFactory();
        requests.setConnectTimeout(Duration.ofSeconds(5));
        requests.setReadTimeout(timeout);
        client = RestClient.builder().baseUrl(base).requestFactory(requests).build();
    }

    public Map<?, ?> get(String path, Jwt jwt, Object... variables) {
        try {
            return client.get().uri(path, variables).headers(headers -> headers.setBearerAuth(jwt.getTokenValue()))
                .retrieve().body(Map.class);
        } catch (RestClientResponseException error) {
            if (error.getStatusCode().value() == 403) throw Api.forbidden();
            if (error.getStatusCode().value() == 404) throw Api.missing();
            throw new Api.Failure(502, "UPSTREAM_ERROR", "A required service did not respond successfully.");
        }
    }

    public RestClient client() { return client; }
}
