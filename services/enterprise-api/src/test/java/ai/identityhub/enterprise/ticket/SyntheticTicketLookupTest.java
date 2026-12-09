package ai.identityhub.enterprise.ticket;

import java.util.HashSet;
import java.util.Optional;
import java.util.Set;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class SyntheticTicketLookupTest {
    private final SyntheticTicketLookup lookup = SyntheticTicketLookup.forAtlasCo();

    @Test
    void returnsThePermittedTicketFromTheCallersTenant() {
        assertEquals(Optional.of(SyntheticTicketLookup.Status.OPEN), lookup.lookup("T-1042"));
    }

    @Test
    void hidesASameTenantTicketOutsideThePermittedIds() {
        assertTrue(lookup.lookup("T-1043").isEmpty());
    }

    @Test
    void hidesATicketInAnotherTenantEvenWhenItsIdIsPermitted() {
        assertTrue(lookup.lookup("T-2042").isEmpty());
    }

    @Test
    void hidesAMissingTicketEvenWhenItsIdIsPermitted() {
        assertTrue(lookup.lookup("T-9999").isEmpty());
    }

    @Test
    void snapshotsTheCallersPermissionSet() {
        var permissions = new HashSet<>(Set.of("T-1042"));
        var caller = new SyntheticTicketLookup.Caller("AtlasCo", permissions);
        var scopedLookup = new SyntheticTicketLookup(caller);

        permissions.clear();
        permissions.add("T-1043");

        assertEquals(Optional.of(SyntheticTicketLookup.Status.OPEN), scopedLookup.lookup("T-1042"));
        assertTrue(scopedLookup.lookup("T-1043").isEmpty());
    }
}
