package ai.identityhub.enterprise.ticket;

import ai.identityhub.enterprise.api.model.TicketLookupError;
import ai.identityhub.enterprise.api.model.TicketLookupError.CodeEnum;
import ai.identityhub.enterprise.ticket.TicketLookupController.TicketUnavailableException;
import org.springframework.context.annotation.Profile;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.method.annotation.HandlerMethodValidationException;

@RestControllerAdvice(assignableTypes = TicketLookupController.class)
@Profile("synthetic")
final class TicketLookupErrors {
    @ExceptionHandler(HandlerMethodValidationException.class)
    ResponseEntity<TicketLookupError> invalidArgument(HandlerMethodValidationException exception) {
        if (exception.isForReturnValue()) {
            throw exception;
        }
        return ResponseEntity.badRequest().body(new TicketLookupError(CodeEnum.INVALID_TICKET_ID));
    }

    @ExceptionHandler(TicketUnavailableException.class)
    ResponseEntity<TicketLookupError> unavailable() {
        return ResponseEntity.status(HttpStatus.NOT_FOUND)
            .body(new TicketLookupError(CodeEnum.TICKET_UNAVAILABLE));
    }
}
