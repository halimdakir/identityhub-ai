package ai.identityhub.enterprise.ticket;

import ai.identityhub.enterprise.api.TicketsApi;
import ai.identityhub.enterprise.api.model.TicketLookupResult;
import ai.identityhub.enterprise.api.model.TicketLookupResult.StatusEnum;
import org.springframework.context.annotation.Profile;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.RestController;

@RestController
@Profile("synthetic")
final class TicketLookupController implements TicketsApi {
    private final SyntheticTicketLookup lookup;

    TicketLookupController(SyntheticTicketLookup lookup) {
        this.lookup = lookup;
    }

    @Override
    public ResponseEntity<TicketLookupResult> lookupTicket(String ticketId) {
        var status = lookup.lookup(ticketId).orElseThrow(TicketUnavailableException::new);
        return ResponseEntity.ok(new TicketLookupResult(ticketId, StatusEnum.fromValue(status.name())));
    }

    static final class TicketUnavailableException extends RuntimeException {}
}
