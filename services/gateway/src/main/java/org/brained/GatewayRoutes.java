package org.brained;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.util.Map;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.cloud.gateway.route.RouteLocator;
import org.springframework.cloud.gateway.route.builder.RouteLocatorBuilder;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpStatus;
import org.springframework.security.config.web.server.ServerHttpSecurity;
import org.springframework.security.web.server.SecurityWebFilterChain;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ServerWebExchange;
import org.springframework.web.server.WebFilter;
import reactor.core.publisher.Mono;

@Configuration
public class GatewayRoutes {
    @Bean
    RouteLocator routes(RouteLocatorBuilder builder,
                        @Value("${PATIENT_URL:http://patient:8080}") String patient,
                        @Value("${IMAGING_URL:http://imaging:8080}") String imaging,
                        @Value("${ANALYSIS_URL:http://analysis:8080}") String analysis,
                        @Value("${DASHBOARD_URL:http://dashboard:8080}") String dashboard) {
        return builder.routes()
            .route("evolution", route -> route.path("/api/v1/patients/{id}/evolution").uri(dashboard))
            .route("patient", route -> route.path("/api/v1/patients", "/api/v1/patients/{id}").uri(patient))
            .route("imaging", route -> route.path("/api/v1/exams", "/api/v1/exams/**").uri(imaging))
            .route("analysis", route -> route.path("/api/v1/analyses", "/api/v1/analyses/**", "/api/v1/audit").uri(analysis))
            .build();
    }

    @Bean
    WebFilter correlation() {
        return (exchange, chain) -> {
            var id = UUID.randomUUID().toString();
            exchange.getResponse().getHeaders().set("X-Correlation-ID", id);
            return chain.filter(exchange.mutate().request(exchange.getRequest().mutate()
                .headers(headers -> headers.set("X-Correlation-ID", id)).build()).build());
        };
    }

    @Bean
    SecurityWebFilterChain security(ServerHttpSecurity http, ObjectMapper json) {
        return http.csrf(ServerHttpSecurity.CsrfSpec::disable)
            .securityContextRepository(org.springframework.security.web.server.context.NoOpServerSecurityContextRepository.getInstance())
            .authorizeExchange(rules -> rules.pathMatchers("/api/v1/health", "/v3/api-docs/**").permitAll().anyExchange().authenticated())
            .oauth2ResourceServer(oauth -> oauth.jwt(org.springframework.security.config.Customizer.withDefaults())
                .authenticationEntryPoint((exchange, error) -> denied(exchange, json, HttpStatus.UNAUTHORIZED)))
            .exceptionHandling(errors -> errors.accessDeniedHandler(
                (exchange, error) -> denied(exchange, json, HttpStatus.FORBIDDEN))).build();
    }

    private Mono<Void> denied(ServerWebExchange exchange, ObjectMapper json, HttpStatus status) {
        exchange.getResponse().setStatusCode(status);
        exchange.getResponse().getHeaders().setContentType(org.springframework.http.MediaType.APPLICATION_JSON);
        return Mono.fromCallable(() -> json.writeValueAsBytes(Map.of(
            "error", status.name(), "message", "Access denied.", "details", Map.of()
        ))).flatMap(body -> exchange.getResponse().writeWith(Mono.just(exchange.getResponse().bufferFactory().wrap(body))));
    }

    @RestController
    static class Health {
        @GetMapping("/api/v1/health")
        Map<String, String> health() { return Map.of("status", "ok"); }
    }
}
