import copy
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID

from fastapi.testclient import TestClient
from backend import dashboard_session as auth, pools
from backend.main import app
from infra import pool_agent as a


def group():
    return dict(id=str(UUID(int=42)), name="Catalogue", company="شركة النور", algorithm="roundrobin",
                port=9200, path="/health", members=[
                    dict(id=str(UUID(int=i)),ip=ip,port=8001,weight=1,drain=False)
                    for i,ip in enumerate(("172.24.4.127","172.24.4.18"),1)])


class Agent(unittest.TestCase):
    def setUp(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(a,ROOT=root,CFG=root/'new',ORIGINAL=root/'old'))
        self.enterContext(patch.object(a,'free',return_value=True))
        self.enterContext(patch.object(a.subprocess,'run',return_value=SimpleNamespace(returncode=0)))
        self.reload=self.enterContext(patch.object(a,'reload_service'))
        self.enterContext(patch.object(a,'atomic',side_effect=lambda path,data:path.write_bytes(data)))
        self.original=b"""frontend cloudpilot_frontend
 bind 192.168.56.10:9000
 default_backend cloudpilot_servers
backend cloudpilot_servers
 balance roundrobin
 option httpchk GET /health
 server web-01 172.24.4.127:8001 check inter 2s fall 2 rise 2
 server web-02 172.24.4.18:8001 check inter 2s fall 2 rise 2
listen cloudpilot_metrics
 bind 127.0.0.1:9101
 stats auth private:secret
"""
        a.ORIGINAL.write_bytes(self.original)
        a.CFG.write_bytes(a.render([]))
        self.read=a.change(dict(op='read'))
        self.body=dict(op='preview',revision=self.read['revision'],group=group(),delete=False)

    def tearDown(self):
        self.assertEqual(a.ORIGINAL.read_bytes(),self.original)

    def test_import_and_preview(self):
        self.assertNotIn('secret',str(self.read))
        self.assertEqual(self.read['original']['port'],9000)
        self.assertEqual(len(self.read['original']['members']),2)
        plan=a.change(self.body)
        self.assertEqual(plan['after'],group())
        self.assertEqual(a.CFG.read_bytes(),a.render([]))
        self.reload.assert_not_called()

    def test_apply_backup_stale_delete(self):
        plan=a.change(self.body)['plan']
        result=a.change(dict(self.body,op='apply',plan=plan))
        self.assertEqual((a.ROOT/result['backup']).read_bytes(),a.render([]))
        self.assertIn(b'weight 1',a.CFG.read_bytes())
        with self.assertRaises(ValueError):
            a.change(self.body)
        rev=a.change(dict(op='read'))['revision']
        with self.assertRaises(ValueError):
            a.change(dict(self.body,revision=rev,group=dict(group(),id=str(UUID(int=74)))))
        delete=dict(self.body,revision=rev,delete=True)
        a.change(dict(delete,op='apply',plan=a.change(delete)['plan']))
        self.assertEqual(a.CFG.read_bytes(),a.render([]))

    def test_failed_reload_rolls_back(self):
        self.reload.side_effect=[RuntimeError(),None]
        with self.assertRaisesRegex(ValueError,'restored'):
            a.change(dict(self.body,op='apply',plan=a.change(self.body)['plan']))
        self.assertEqual(a.CFG.read_bytes(),a.render([]))
        self.assertEqual(self.reload.call_count,2)

    def test_invalid_input_and_plan(self):
        for kwargs in [dict(path='/\nbind'),dict(port=9000),dict(algorithm='evil'),dict(members=[])]:
            with self.assertRaises(ValueError):
                a.check_group(dict(group(),**kwargs))
        for kwargs in [dict(weight=257),dict(ip='127.0.0.1'),dict(port=-1),dict(ip='169.254.169.254')]:
            g=group()
            g['members'][0].update(kwargs)
            with self.assertRaises(ValueError):
                a.check_group(g)
        with self.assertRaises(ValueError):
            a.change(dict(self.body,op='apply',plan='b'*64))
        self.reload.assert_not_called()

    def test_drain_and_remove(self):
        g=group()
        a.CFG.write_bytes(a.render([g]))
        remove=copy.deepcopy(g)
        member=remove['members'].pop()
        def preview():
            return a.change(dict(self.body,group=remove,revision=a.change(dict(op='read'))['revision']))
        with self.assertRaisesRegex(ValueError,'Drain'):
            preview()
        g['members'][1]['drain']=True
        a.CFG.write_bytes(a.render([g]))
        self.assertIn(b'weight 0',a.CFG.read_bytes())
        row=dict(pxname=a.key(g),svname=member['id'],scur='1')
        with patch.object(a,'stats',return_value=[row]):
            with self.assertRaisesRegex(ValueError,'connections'):
                preview()
            row['scur']='0'
            self.assertEqual(preview()['after'],remove)


class PoolAPI(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(app,base_url=auth.ORIGIN,client=('127.0.0.1',1111),
            headers={'Origin':auth.ORIGIN,'X-CloudPilot':'dashboard','X-Control-Mode':'live'})
        self.enterContext(patch.object(auth,'_sessions',{'test':float('inf')}))
        self.client.cookies.set(auth.COOKIE,'test')
        self.remote=self.enterContext(patch.object(pools,'remote',return_value={'plan':'a'*64}))
        self.conn=self.enterContext(patch.object(pools.controls,'get_controller')).return_value
        self.conn.session.get_project_id.return_value='demo'
        self.body=dict(group=group(),revision='a'*64)

    def test_preview_is_default(self):
        with patch.object(auth,'config',return_value={}):
            self.assertEqual(self.client.post('/api/pools/apply',json=dict(self.body,plan='a'*64)).status_code,403)
        self.client.cookies.clear()
        self.assertEqual(self.client.get('/api/pools').status_code,401)
        self.remote.assert_not_called()

    def test_foreign_or_fixed_address(self):
        vms=[SimpleNamespace(id=m['id'],project_id='demo',status='ACTIVE',addresses={
            'net':[{'addr':m['ip'],'version':4,'OS-EXT-IPS:type':'floating'}]}) for m in group()['members']]
        self.conn.compute.servers.return_value=vms
        self.assertEqual(self.client.post('/api/pools/preview',json=self.body).status_code,200)
        vms[0].project_id='other'
        self.assertEqual(self.client.post('/api/pools/preview',json=self.body).status_code,409)
        vms[0].project_id='demo'
        vms[0].addresses['net'][0]['OS-EXT-IPS:type']='fixed'
        self.assertEqual(self.client.post('/api/pools/preview',json=self.body).status_code,409)
        self.remote.assert_called_once()
