from __future__ import annotations

import asyncio
import logging
from typing import Any, Callable, Coroutine

logger = logging.getLogger(__name__)

class Event:
    """A generic event for agent communication."""
    def __init__(self, topic: str, payload: dict[str, Any] | Any = None):
        self.topic = topic
        self.payload = payload

class BaseAgent:
    """
    Base class for autonomous agents in the STRATOS Multi-Agent System.
    Agents communicate via an event bus (or broker) asynchronously.
    """
    def __init__(self, name: str):
        self.name = name
        self.inbox: asyncio.Queue[Event] = asyncio.Queue()
        self._task: asyncio.Task | None = None
        self._handlers: dict[str, list[Callable[[Event], Coroutine[Any, Any, None]]]] = {}
        self._broker = None # Assuming a central broker sets this or we pass an orchestrator

    def subscribe(self, topic: str, handler: Callable[[Event], Coroutine[Any, Any, None]]):
        if topic not in self._handlers:
            self._handlers[topic] = []
        self._handlers[topic].append(handler)

    async def put_event(self, event: Event):
        await self.inbox.put(event)

    def attach_broker(self, broker):
        self._broker = broker

    async def publish(self, event: Event):
        """Publish an event to the orchestrator/broker to be routed to other agents."""
        if self._broker:
            await self._broker.route_event(event)
        else:
            logger.warning(f"[{self.name}] No broker attached. Event {event.topic} dropped.")

    async def _process_loop(self):
        logger.info(f"[{self.name}] Agent started.")
        while True:
            try:
                event = await self.inbox.get()
                handlers = self._handlers.get(event.topic, [])
                for handler in handlers:
                    try:
                        await handler(event)
                    except Exception as e:
                        logger.error(f"[{self.name}] Error handling event {event.topic}: {e}", exc_info=True)
                self.inbox.task_done()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"[{self.name}] Inbox processing error: {e}")

    def start(self):
        if self._task is None:
            self._task = asyncio.create_task(self._process_loop())

    def stop(self):
        if self._task:
            self._task.cancel()
            self._task = None
            logger.info(f"[{self.name}] Agent stopped.")

class AgentOrchestrator:
    """Simple event broker that routes messages between agents."""
    def __init__(self):
        self.agents: list[BaseAgent] = []

    def register_agent(self, agent: BaseAgent):
        self.agents.append(agent)
        agent.attach_broker(self)
        agent.start()

    async def route_event(self, event: Event):
        """Route an event to all agents (multicast). Agents decide whether to process it based on subscriptions."""
        for agent in self.agents:
            if event.topic in agent._handlers:
                await agent.put_event(event)

    def stop_all(self):
        for agent in self.agents:
            agent.stop()
