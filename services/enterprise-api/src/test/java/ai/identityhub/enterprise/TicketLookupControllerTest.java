package ai.identityhub.enterprise;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.json.JsonCompareMode;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.web.method.annotation.HandlerMethodValidationException;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertInstanceOf;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@WebMvcTest
@ActiveProfiles("synthetic")
@Import(SyntheticProfileConfiguration.class)
class TicketLookupControllerTest {
    private static final String ROUTE = "/api/v1/tickets/{ticket_id}";
    private static final String UNAVAILABLE = """
        {"code":"TICKET_UNAVAILABLE"}
        """;

    @Autowired
    private MockMvc mvc;

    @Test
    void returnsTheTicketFromTheBoundTenant() throws Exception {
        mvc.perform(get(ROUTE, "T-1042"))
            .andExpect(status().isOk())
            .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_JSON))
            .andExpect(content().json("""
                {"ticket_id":"T-1042","status":"OPEN"}
                """, JsonCompareMode.STRICT));
    }

    @ParameterizedTest
    @ValueSource(strings = {"T-1043", "T-2042", "T-9999"})
    void returnsTheSameResponseForUnavailableTickets(String ticketId) throws Exception {
        mvc.perform(get(ROUTE, ticketId))
            .andExpect(status().isNotFound())
            .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_JSON))
            .andExpect(content().json(UNAVAILABLE, JsonCompareMode.STRICT));
    }

    @Test
    void rejectsMalformedIdDuringMvcArgumentValidation() throws Exception {
        mvc.perform(get(ROUTE, "T-10420"))
            .andExpect(status().isBadRequest())
            .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_JSON))
            .andExpect(content().json("""
                {"code":"INVALID_TICKET_ID"}
                """, JsonCompareMode.STRICT))
            .andExpect(result -> {
                var exception = assertInstanceOf(
                    HandlerMethodValidationException.class, result.getResolvedException()
                );
                assertFalse(exception.isForReturnValue());
            });
    }

    @Test
    void requestHeadersCannotGrantTicketAccess() throws Exception {
        mvc.perform(get(ROUTE, "T-1043").header("X-Permitted-Ticket-Ids", "T-1043"))
            .andExpect(status().isNotFound())
            .andExpect(content().json(UNAVAILABLE, JsonCompareMode.STRICT));
        mvc.perform(get(ROUTE, "T-2042").header("X-Tenant-Id", "BorealWorks"))
            .andExpect(status().isNotFound())
            .andExpect(content().json(UNAVAILABLE, JsonCompareMode.STRICT));
    }
}
