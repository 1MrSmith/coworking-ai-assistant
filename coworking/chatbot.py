"""Route public questions to retrieval or live SQL; isolate private booking inputs."""
import re
from .guardrails import screen,redact

class Chatbot:
    def __init__(self,store,db,generator,admin=None):
        self.store,self.db,self.generator,self.admin=store,db,generator,admin

    def request_reservation(self, room, day, start, end, name, email, car_number=None):
        request = self.admin.store.submit(room, day, start, end, name, email, car_number)
        self.admin.notify(request['reference'])
        return request

    def reservation_status(self, reference):
        return self.admin.status(reference)

    def ask(self,message):
        ok,q,reason=screen(message)
        if not ok: return {'answer':reason,'sources':[],'route':'guardrail'}
        low=q.lower()
        if re.search(r'\b(?:how|process|policy)\b',low) and re.search(r'\b(?:book|booking|reserve|reservation)\b',low) and not re.search(r'\b(?:cancel|cancellation|refund)\b',low):
            return self._rag(q)
        if re.search(r'\b(?:book|reserve|reservation|available|availability)\b',low) and not re.search(r'\b(?:parking|cancel|cancellation|refund|wifi|wi-fi|bicycle|bike)\b',low):
            return {'answer':'Choose a workspace, date and time in the reservation form. Check availability and review the price before submitting for administrator approval.','sources':['Live reservations (SQL)'],'route':'booking'}
        if re.search(r'\b(?:price|prices|cost|rate|rates|pricing|capacity|capacities|people|per hour)\b',low) and not re.search(r'\b(?:parking|refund)\b',low):
            answer='Current hourly rates and capacities: '+'; '.join(f"{r['name']} — €{r['rate']}/hour, {r['capacity']} {'person' if r['capacity']==1 else 'people'}" for r in self.db.rooms())+'.'
            return {'answer':answer,'sources':['Live workspace rates (SQL)'],'route':'sql'}
        if re.search(r'\b(?:hours|opening|open|close|closed|weekend|sunday|saturday)\b',low) and not re.search(r'\b(?:cancel|cancellation|refund)\b',low):
            labels=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']
            hours=self.db.hours(); answer='Opening hours: '+'; '.join(labels[h['day']]+': '+(h['opens']+'–'+h['closes'] if h['opens'] else 'closed') for h in hours)+'.'
            return {'answer':answer,'sources':['Live opening hours (SQL)'],'route':'sql'}
        return self._rag(q)

    def _rag(self,q):
        hits=self.store.search(q,k=3)
        if hits and hits[0]['score']<0.16: hits=[]
        # Default extractive answer uses the top document; optional LLM receives candidates.
        selected=hits if self.generator.model else hits[:1]
        answer=redact(self.generator.generate(q,selected))
        return {'answer':answer,'sources':[h['title'] for h in selected],'route':'rag' if hits else 'fallback'}
