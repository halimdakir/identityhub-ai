package ai.identityhub.enterprise;

import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Socket;

import ai.identityhub.enterprise.ticket.SyntheticTicketLookup;
import org.apache.coyote.AbstractProtocol;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.tomcat.TomcatWebServer;
import org.springframework.boot.web.server.servlet.context.ServletWebServerApplicationContext;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.core.NestedExceptionUtils;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertInstanceOf;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class SyntheticProfileTest {
    @Test
    void defaultStartupHasNoWebServerOrFixtureLookup() {
        try (var context = start("--server.port=0")) {
            assertFalse(context instanceof ServletWebServerApplicationContext);
            assertTrue(context.getBeansOfType(SyntheticTicketLookup.class).isEmpty());
        }
    }

    @Test
    void activeSyntheticProfileStartsTomcatOnIpv4Loopback() throws Exception {
        try (var context = start("--spring.profiles.active=synthetic", "--server.port=0")) {
            var webContext = assertInstanceOf(ServletWebServerApplicationContext.class, context);
            var server = assertInstanceOf(TomcatWebServer.class, webContext.getWebServer());
            var protocol = assertInstanceOf(
                AbstractProtocol.class, server.getTomcat().getConnector().getProtocolHandler()
            );
            var loopback = InetAddress.ofLiteral("127.0.0.1");
            assertEquals(loopback, protocol.getAddress());
            assertEquals(1, context.getBeansOfType(SyntheticTicketLookup.class).size());

            try (var socket = new Socket()) {
                socket.connect(new InetSocketAddress(loopback, server.getPort()), 2_000);
            }
        }
    }

    @Test
    void syntheticProfileCannotBeEnabledAsADefault() {
        var exception = assertThrows(RuntimeException.class, () -> {
            try (var ignored = start("--spring.profiles.default=synthetic", "--server.port=0")) {
                // Close the context if a regression allows startup.
            }
        });
        var cause = assertInstanceOf(IllegalStateException.class, NestedExceptionUtils.getMostSpecificCause(exception));
        assertEquals("The synthetic profile must be explicitly active.", cause.getMessage());
    }

    @ParameterizedTest
    @ValueSource(strings = {"0.0.0.0", "::", "192.0.2.1"})
    void rejectsUnsafeBindOverrides(String address) {
        var exception = assertThrows(RuntimeException.class, () -> {
            try (var ignored = start("--spring.profiles.active=synthetic", "--server.port=0",
                "--server.address=" + address)) {
                // Close the context if a regression allows startup.
            }
        });
        var cause = assertInstanceOf(IllegalStateException.class, NestedExceptionUtils.getMostSpecificCause(exception));
        assertEquals("The synthetic profile requires server.address=127.0.0.1.", cause.getMessage());
    }

    private static ConfigurableApplicationContext start(String... args) {
        return SpringApplication.run(EnterpriseApiApplication.class, args);
    }
}
