package org.brained;

import java.security.Security;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.scheduling.annotation.EnableScheduling;
@EnableScheduling
@SpringBootApplication
public class AnalysisApplication {
    public static void main(String[] args) {
        // Compose service addresses can change when a container stops and restarts.
        Security.setProperty("networkaddress.cache.ttl", "5");
        Security.setProperty("networkaddress.cache.negative.ttl", "0");
        SpringApplication.run(AnalysisApplication.class, args);
    }
}
