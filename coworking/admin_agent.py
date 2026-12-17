"""Second agent: deterministic LangChain tool workflow, with explicit offline fallback.

No model is permitted to decide a reservation. The administrator's authenticated
choice is the only input that can trigger the decision tool.
"""
from .database import BookingError
from .mcp_client import ReservationMCPClient, MCPError


class AdministratorAgent:
    def __init__(self, store, require_langchain=False):
        self.store = store
        self.storage = ReservationMCPClient(store.db.path)
        self.backend = 'python-fallback'
        self._tools = {'notify': self._notify, 'inbox': self._inbox,
                       'decision': self._decision, 'decision_only': self._decision_only, 'status': self._status}
        try:
            from langchain_core.runnables import RunnableLambda
            from langchain_core.tools import StructuredTool
        except ModuleNotFoundError as e:
            if require_langchain or e.name != 'langchain_core':
                raise
            self.workflow = self._direct
        else:
            tools = {name: StructuredTool.from_function(func, name=name)
                     for name, func in self._tools.items()}
            self.workflow = RunnableLambda(lambda event: tools[event['action']].invoke(event['args'])).invoke
            self.backend = 'langchain-core'

    def _direct(self, event):
        return self._tools[event['action']](**event['args'])

    def _notify(self, reference: str) -> dict:
        """Generate an administrator notification from a persisted reservation request."""
        r = self.store.status(reference)
        return {'reference': reference, 'status': r['status'],
                'message': f"Approval requested: {r['room']} | {r['day']} | {r['start']}–{r['end']} | EUR {r['total']:.2f}"}

    def _inbox(self) -> list:
        """Retrieve the durable administrator inbox, without guest contact details."""
        return [{**r, 'message': self._notify(r['reference'])['message']} for r in self.store.pending()]

    def _decision_only(self, reference: str, decision: str) -> dict:
        """Commit the human decision without storage; graph owns the next node."""
        return self.store.decide(reference, decision)

    def _decision(self, reference: str, decision: str) -> dict:
        """Apply an explicit authenticated human decision to a reservation request."""
        result = self.store.decide(reference, decision)
        if result['status'] == 'approved':
            try: self.storage.export(reference)
            except MCPError: pass  # Durable pending marker; administrator can retry.
        return self.store.status(reference)

    def retry_storage(self):
        return self.storage.export()

    def _status(self, reference: str) -> dict:
        """Return the contact-free reservation status to the customer agent."""
        return self.store.status(reference)

    def notify(self, reference):
        return self.workflow({'action':'notify','args':{'reference':reference}})

    def inbox(self):
        return self.workflow({'action':'inbox','args':{}})

    def decide(self, reference, decision):
        if not isinstance(reference, str) or decision not in ('approve','refuse'):
            raise BookingError('Invalid decision.')
        return self.workflow({'action':'decision','args':{'reference':reference,'decision':decision}})

    def decide_only(self, reference, decision):
        if not isinstance(reference, str) or decision not in ('approve','refuse'):
            raise BookingError('Invalid decision.')
        return self.workflow({'action':'decision_only','args':{'reference':reference,'decision':decision}})

    def status(self, reference):
        if not isinstance(reference, str):
            raise BookingError('Invalid reference.')
        return self.workflow({'action':'status','args':{'reference':reference}})
