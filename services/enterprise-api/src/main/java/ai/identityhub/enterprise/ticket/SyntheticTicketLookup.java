package ai.identityhub.enterprise.ticket;

import java.util.Map;
import java.util.Objects;
import java.util.Optional;
import java.util.Set;

/** Read-only ticket lookup bound to a Java-owned fixture caller. */
public final class SyntheticTicketLookup {
    private static final String ATLAS_CO = "AtlasCo";
    private static final String BOREAL_WORKS = "BorealWorks";
    private static final Map<TicketKey, Status> TICKETS = Map.of(
        new TicketKey(ATLAS_CO, "T-1042"), Status.OPEN,
        new TicketKey(ATLAS_CO, "T-1043"), Status.IN_PROGRESS,
        new TicketKey(BOREAL_WORKS, "T-1042"), Status.CLOSED,
        new TicketKey(BOREAL_WORKS, "T-2042"), Status.IN_PROGRESS
    );

    private final Caller caller;

    SyntheticTicketLookup(Caller caller) {
        this.caller = Objects.requireNonNull(caller, "caller");
    }

    public static SyntheticTicketLookup forAtlasCo() {
        return new SyntheticTicketLookup(new Caller(ATLAS_CO, Set.of("T-1042", "T-2042", "T-9999")));
    }

    public Optional<Status> lookup(String ticketId) {
        if (!caller.permittedTicketIds().contains(ticketId)) {
            return Optional.empty();
        }
        return Optional.ofNullable(TICKETS.get(new TicketKey(caller.tenantId(), ticketId)));
    }

    record Caller(String tenantId, Set<String> permittedTicketIds) {
        Caller {
            Objects.requireNonNull(tenantId, "tenantId");
            permittedTicketIds = Set.copyOf(permittedTicketIds);
        }
    }

    private record TicketKey(String tenantId, String ticketId) {}

    public enum Status {
        OPEN, IN_PROGRESS, CLOSED
    }
}
