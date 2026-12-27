"""No SSH, systemd or OpenStack needed."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID
from infra import pool_agent as agent
from backend.pools import Change

BASE = b"""# Managed by CloudPilot setup.sh cloudpilot
global
    maxconn 256
defaults
    mode http
    timeout connect 500ms
frontend cloudpilot_frontend
    bind 192.168.56.10:9000
    default_backend cloudpilot_servers
backend cloudpilot_servers
    balance roundrobin
    option httpchk GET /health
    http-check expect status 200
    retries 1
    option redispatch 1
    retry-on conn-failure empty-response response-timeout
    http-request disable-l7-retry unless { method GET HEAD }
    server web-01 172.24.4.127:8001 check inter 2s fall 2 rise 2
    server web-02 172.24.4.18:8001 check inter 2s fall 2 rise 2
listen cloudpilot_metrics
    bind 127.0.0.1:9101
    stats enable
    stats uri /stats
    stats scope cloudpilot_frontend
    stats scope cloudpilot_servers
"""


class OriginalPool(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(agent, ROOT=root, CFG=root/'pools.cfg', ORIGINAL=root/'cloudpilot.cfg'))
        agent.ORIGINAL.write_bytes(BASE)
        agent.CFG.write_bytes(agent.render([]))
        self.enterContext(patch.object(agent, 'free', return_value=True))
        self.enterContext(patch.object(agent.os, 'fchown', create=True))
        self.enterContext(patch.object(agent.os, 'fchmod', create=True))
        self.enterContext(patch.object(agent.subprocess, 'run')).return_value.returncode = 0
        self.probe = self.enterContext(patch.object(agent, 'healthy', return_value=True))
        self.activate = self.enterContext(patch.object(agent, 'activate_original'))
        self.group = dict(id='original',company='النور',name='Shop',port=9000,path='/health',
                          algorithm='roundrobin', members=[
                              dict(id=str(UUID(int=i)),ip='172.24.4.'+ip,weight=1,port=8001,drain=False)
                              for i,ip in enumerate(['127','18','70'],1)])
        self.refresh()

    def refresh(self):
        revision = agent.change({'op':'read'})['revision']
        self.req = Change(group=self.group, revision=revision).model_dump(mode='json')
        self.req['op'] = 'preview'

    def apply(self):
        preview = agent.change(self.req)
        return agent.change(dict(self.req, op='apply',plan=preview['plan']))

    def tearDown(self):
        self.assertEqual(agent.CFG.read_bytes(),agent.render([]))

    def test_add_preserves_directives_and_aliases(self):
        self.req['group']['members'].reverse()
        self.assertEqual(agent.change(self.req)['after']['members'][2]['id'],'web-03')
        self.assertEqual(agent.ORIGINAL.read_bytes(),BASE)
        self.activate.assert_not_called()
        result = self.apply()
        self.assertEqual((agent.ROOT/result['backup']).read_bytes(),BASE)
        new = agent.ORIGINAL.read_bytes()
        self.assertEqual(b''.join(line for line in new.splitlines(True)
                          if not line.startswith(b'# CloudPilot-9000 ') and b'server web-03' not in line),BASE)
        parsed = agent.imported(new.decode())
        self.assertEqual(parsed['company'],'النور')
        self.assertEqual(parsed['members'][2]['uuid'],str(UUID(int=3)))

    def test_failed_health_preflight(self):
        self.probe.return_value=False
        with self.assertRaisesRegex(ValueError,'HTTP 200'):
            self.apply()
        self.activate.assert_not_called()
        self.assertEqual(agent.ORIGINAL.read_bytes(),BASE)

    def test_rollback(self):
        self.activate.side_effect=[RuntimeError(),None]
        with self.assertRaisesRegex(ValueError,'restored'):
            self.apply()
        self.assertEqual(self.activate.call_count,2)
        self.assertEqual(agent.ORIGINAL.read_bytes(),BASE)

    def test_listener_guards(self):
        for update in [dict(port=9200),dict(path='/health\nbind'),dict(algorithm='invalid')]:
            with self.assertRaises(ValueError):
                agent.change(dict(self.req,group=dict(self.group,**update)))
        with self.assertRaises(ValueError):
            agent.change(dict(self.req,delete=True))
        with self.assertRaises(ValueError):
            agent.change(dict(self.req,op='apply',plan='0'*64))
        self.assertEqual(agent.ORIGINAL.read_bytes(),BASE)

    def test_drain_and_remove(self):
        self.apply()
        self.refresh()
        self.req['group']['members'].pop()
        with self.assertRaisesRegex(ValueError,'Drain'):
            self.apply()
        self.group['members'][2].update(drain=True,weight=4)
        self.refresh()
        self.apply()
        self.assertIn(b'weight 0',agent.ORIGINAL.read_bytes())
        self.assertEqual(agent.imported(agent.ORIGINAL.read_text())['members'][2]['weight'],4)
        self.group['members'].pop()
        self.refresh()
        with patch.object(agent,'original_rows',return_value={'web-03':dict(scur='1',weight='0')}) as rows:
            with self.assertRaisesRegex(ValueError,'zero sessions'):
                self.apply()
            rows.return_value['web-03']['scur']='0'
            self.apply()
        self.assertNotIn(b'web-03',agent.ORIGINAL.read_bytes())
