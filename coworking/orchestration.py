"""Event-driven workflow: one graph invocation per trusted HTTP event.

SQLite holds the durable human approval boundary. No contact data is persisted
in graph checkpoints or sent to an LLM. A later authenticated event resumes the
business process by reference, not by replaying the submit node.
"""
from typing import Any, TypedDict
from .database import BookingError
from .mcp_client import MCPError


class WorkflowState(TypedDict, total=False):
    event: str
    payload: dict[str, Any]
    result: dict[str, Any]
    trace: list[str]


class ReservationWorkflow:
    """Real StateGraph when installed; explicit, identical offline node runner."""

    def __init__(self, bot, require_langgraph=False):
        self.bot = bot
        self.nodes = {
            'user_interaction': self._user_interaction,
            'submit_request': self._submit_request,
            'notify_administrator': self._notify_administrator,
            'administrator_inbox': self._administrator_inbox,
            'administrator_approval': self._administrator_approval,
            'record_data': self._record_data,
            'reservation_status': self._reservation_status,
            'retry_storage': self._retry_storage,
        }
        self.entries = {
            'chat': 'user_interaction', 'quote': 'user_interaction',
            'reserve': 'submit_request', 'inbox': 'administrator_inbox',
            'decision': 'administrator_approval', 'status': 'reservation_status',
            'retry': 'retry_storage',
        }
        self.backend = 'python-fallback'
        self.graph = None
        try:
            from langgraph.graph import StateGraph, START, END
        except ModuleNotFoundError as exc:
            if require_langgraph or exc.name != 'langgraph':
                raise
        else:
            builder = StateGraph(WorkflowState)
            for name, node in self.nodes.items():
                builder.add_node(name, node)
            builder.add_conditional_edges(START, self._entry, {n:n for n in self.entries.values()})
            builder.add_edge('submit_request', 'notify_administrator')
            builder.add_conditional_edges('administrator_approval', self._after_decision,
                                          {'record_data':'record_data', 'end':END})
            for name in self.nodes:
                if name not in ('submit_request', 'administrator_approval'):
                    builder.add_edge(name, END)
            self.graph = builder.compile()
            self.backend = 'langgraph'

    def _entry(self, state):
        try:
            return self.entries[state['event']]
        except KeyError:
            raise BookingError('Unknown workflow event.') from None

    @staticmethod
    def _after_decision(state):
        return 'record_data' if state['result']['status'] == 'approved' else 'end'

    @staticmethod
    def _update(state, node, result):
        return {'result': result, 'trace': [*state.get('trace', []), node]}

    def _user_interaction(self, state):
        p = state['payload']
        if state['event'] == 'chat':
            result = self.bot.ask(p.get('message'))
        else:
            result = self.bot.db.quote(*(p.get(k) for k in ('room','day','start','end')))
        return self._update(state, 'user_interaction', result)

    def _submit_request(self, state):
        p = state['payload']
        result = self.bot.admin.store.submit(*(p.get(k) for k in
                    ('room','day','start','end','name','email','car_number')))
        return self._update(state, 'submit_request', result)

    def _notify_administrator(self, state):
        result = state['result']
        self.bot.admin.notify(result['reference'])
        return self._update(state, 'notify_administrator', result)

    def _administrator_inbox(self, state):
        result = {'requests': self.bot.admin.inbox(), 'backend': self.bot.admin.backend,
                  'orchestrator': self.backend}
        return self._update(state, 'administrator_inbox', result)

    def _administrator_approval(self, state):
        p = state['payload']
        result = self.bot.admin.decide_only(p.get('reference'), p.get('decision'))
        return self._update(state, 'administrator_approval', result)

    def _record_data(self, state):
        ref = state['result']['reference']
        try:
            self.bot.admin.storage.export(ref)
        except MCPError:
            pass  # The committed pending export is retryable, even after restart.
        return self._update(state, 'record_data', self.bot.admin.status(ref))

    def _reservation_status(self, state):
        return self._update(state, 'reservation_status',
                            self.bot.admin.status(state['payload'].get('reference')))

    def _retry_storage(self, state):
        return self._update(state, 'retry_storage', self.bot.admin.retry_storage())

    def invoke(self, event, payload=None):
        state = {'event': event, 'payload': payload or {}, 'trace': []}
        if self.graph is not None:
            return self.graph.invoke(state)
        # Same node functions, entry routes and conditional transition; not LangGraph.
        name = self._entry(state)
        while name != 'end':
            state.update(self.nodes[name](state))
            if name == 'submit_request':
                name = 'notify_administrator'
            elif name == 'administrator_approval':
                name = self._after_decision(state)
            else:
                name = 'end'
        return state

    def run(self, event, payload=None):
        return self.invoke(event, payload)['result']
