package ai.identityhub.enterprise;

import java.net.InetAddress;
import java.util.Arrays;

import ai.identityhub.enterprise.ticket.SyntheticTicketLookup;
import org.springframework.boot.tomcat.servlet.TomcatServletWebServerFactory;
import org.springframework.boot.web.server.WebServerFactoryCustomizer;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Profile;
import org.springframework.core.env.Environment;

@Configuration(proxyBeanMethods = false)
@Profile("synthetic")
class SyntheticProfileConfiguration {
    private static final InetAddress LOOPBACK = InetAddress.ofLiteral("127.0.0.1");

    SyntheticProfileConfiguration(Environment environment) {
        if (!Arrays.asList(environment.getActiveProfiles()).contains("synthetic")) {
            throw new IllegalStateException("The synthetic profile must be explicitly active.");
        }
    }

    @Bean
    SyntheticTicketLookup syntheticTicketLookup() {
        return SyntheticTicketLookup.forAtlasCo();
    }

    @Bean
    WebServerFactoryCustomizer<TomcatServletWebServerFactory> requireLoopbackAddress() {
        return factory -> {
            // Boot applies its ordered server property customizer before this one.
            if (!LOOPBACK.equals(factory.getAddress())) {
                throw new IllegalStateException("The synthetic profile requires server.address=127.0.0.1.");
            }
        };
    }
}
