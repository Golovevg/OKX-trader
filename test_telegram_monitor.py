import unittest
from telegram_monitor import reply

class MonitorTests(unittest.TestCase):
    def message(self, text='/status', uid=1, cid=1, kind='private'):
        return {'message':{'from':{'id':uid,'is_bot':False},'chat':{'id':cid,'type':kind},'text':text}}
    def call(self,u,**kw):
        return reply(u,allowed_users={1},chat_id=1,status=kw.get('status',{'mode':'research','paused':False}),metrics=kw.get('metrics'))
    def test_auth(self):
        for u in (self.message(uid=2),self.message(cid=2),self.message(kind='group'),self.message(uid=True),{},None): self.assertIsNone(self.call(u))
    def test_status(self): self.assertIn('Trading: disabled',self.call(self.message()))
    def test_no_control(self):
        for c in ('/resume','/closeall','/stop','/pause'): self.assertIn('Unsupported',self.call(self.message(c)))
    def test_unsafe(self): self.assertIn('unsafe',self.call(self.message(),status={'mode':'live','paused':False}))
    def test_stats(self):
        r=self.call(self.message('/stats'),metrics={'final':'100','sharpe':'NaN','secret':'TOKEN'})
        self.assertIn('100.0000',r); self.assertNotIn('TOKEN',r); self.assertNotIn('NaN',r)
    def test_health(self): self.assertIn('not independently checked',self.call(self.message('/health')))

    def test_observed_status_and_stale_rejection(self):
        from telegram_monitor import observed_reply
        for state in ('recent_report','paused','halted','error_reported','stale','invalid','unknown'):
            observation={'engine_observation':{'state':state,'paused':True}}
            result=observed_reply(self.message(),allowed_users={1},chat_id=1,observation=observation)
            if state in ('stale','invalid','unknown'):
                self.assertIn('unavailable',result)
            else:
                self.assertIn('Paper observation: '+state,result)
                self.assertIn('Trading: disabled',result)
            self.assertIsNone(observed_reply(self.message(uid=2),allowed_users={1},chat_id=1,observation=observation))

    def test_observed_live_process_with_stale_report_is_not_healthy(self):
        from telegram_monitor import observed_reply
        o={'engine_observation':{'state':'stale','paused':None,'liveness_verified':True,'worker_alive':False}}
        result=observed_reply(self.message('/health'),allowed_users={1},chat_id=1,observation=o)
        self.assertIn('unavailable',result)
        self.assertIn('worker: stopped',result)
        self.assertNotIn('Trading: enabled',result)
