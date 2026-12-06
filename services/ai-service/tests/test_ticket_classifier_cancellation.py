import asyncio

import pytest

from identityhub_ai.classification.ticket_classifier import TicketClassifier
from identityhub_ai.model_request import ModelRequest


@pytest.mark.asyncio
async def test_caller_cancellation_reaches_provider_and_runs_cleanup() -> None:
    started = asyncio.Event()
    pending_reply: asyncio.Future[str] = asyncio.get_running_loop().create_future()

    class WaitingProvider:
        call_count = 0
        cleaned_up = False

        async def generate(self, request: ModelRequest) -> str:
            self.call_count += 1
            started.set()
            try:
                return await pending_reply
            finally:
                self.cleaned_up = True

    provider = WaitingProvider()
    classifier = TicketClassifier(provider, "Synthetic policy", provider_timeout_seconds=60)

    async with asyncio.TaskGroup() as group:
        task = group.create_task(classifier.classify("Synthetic ticket"))
        await asyncio.wait_for(started.wait(), timeout=2)
        task.cancel()
        done, _ = await asyncio.wait({task}, timeout=2)
        assert task in done
        with pytest.raises(asyncio.CancelledError):
            await task

    assert pending_reply.cancelled()
    assert provider.cleaned_up
    assert provider.call_count == 1
