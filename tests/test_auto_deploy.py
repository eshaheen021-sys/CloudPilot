"""No guest changes. Use the same production routing and deployment decision code."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace as Obj
from uuid import UUID
from fastapi.testclient import TestClient
from backend import dashboard_session as auth, controls
from backend.main import app
from infra import pool_agent as agent, site_deploy as site


class Console(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(app,base_url=auth.ORIGIN,client=('127.0.0.1',1245),
                               headers={'Origin':auth.ORIGIN,'X-CloudPilot':'dashboard'})
        self.enterContext(patch.object(auth,'_sessions',{'test':float('inf')}))
        self.enterContext(patch.object(auth,'config',return_value={'CLOUDPILOT_CONTROL_MODE':'live'}))
        self.client.cookies.set(auth.COOKIE,'test')
        self.conn=self.enterContext(patch.object(controls,'get_controller')).return_value
        self.conn.session.get_project_id.return_value='lab'
        self.vm=Obj(id=str(UUID(int=5)),project_id='lab',status='ACTIVE')
        self.conn.compute.get_server.return_value=self.vm
        self.url='/api/openstack/servers/'+self.vm.id+'/console'

    def test_console_and_log(self):
        self.conn.compute.create_console.return_value={'url':'http://192.168.56.10:6080/vnc.html?token=test'}
        self.conn.compute.get_server_console_output.return_value={'output':'Booting'}
        response=self.client.post(self.url)
        self.assertEqual(response.status_code,200)
        self.assertIn('no-store',response.headers['cache-control'])
        self.assertEqual(self.client.get(self.url+'-log').json()['output'],'Booting')
        self.conn.compute.create_console.assert_called_once_with(self.vm.id,'novnc','vnc')

    def test_denied(self):
        self.vm.project_id='foreign'
        self.assertEqual(self.client.post(self.url).status_code,403)
        self.assertEqual(self.client.get(self.url+'-log').status_code,403)
        self.vm.project_id='lab'
        self.vm.status='SHUTOFF'
        self.assertEqual(self.client.post(self.url).status_code,409)
        self.client.cookies.clear()
        self.assertEqual(self.client.post(self.url).status_code,401)
        self.conn.compute.create_console.assert_not_called()

    def test_untrusted_url(self):
        self.conn.compute.create_console.return_value={'url':'http://192.168.56.10:6080@other/vnc'}
        self.assertEqual(self.client.post(self.url).status_code,409)


real_provision=site.provision


class Deployment(unittest.TestCase):
    def setUp(self):
        self.members=[dict(id=str(UUID(int=i)),ip='172.24.4.'+str(i),port=8001,weight=1,drain=False)
                      for i in (11,12,13)]
        self.current=dict(id=str(UUID(int=41)),path='/health',members=self.members[:2])
        self.group=dict(self.current,members=self.members)
        self.req=dict(deploy=True,op='apply',delete=False,group=self.group)
        self.rows=[dict(pxname=agent.key(self.current),svname=m['id'],status=s)
                   for m,s in zip(self.members,['DOWN','UP','UP'])]
        self.enterContext(patch.object(agent,'stats',return_value=self.rows))
        self.enterContext(patch.object(agent,'healthy',return_value=True))
        self.copy=self.enterContext(patch.object(site,'provision',return_value={'files':4}))

    def deploy(self):
        return agent.deployment(self.req,self.current,self.group,set())

    def test_only_up_same_group(self):
        self.assertEqual(self.deploy(),{'files':4})
        sources,targets,_=self.copy.call_args.args
        self.assertEqual(sources,[self.members[1]])
        self.assertEqual([m['ip'] for m in targets],['172.24.4.13'])

    def test_original_alias_health(self):
        self.current['id']='original'
        original=[dict(m,id='web-0'+str(i)) for i,m in enumerate(self.members,1)]
        self.current['members']=original[:2]
        with patch.object(agent,'original_rows',return_value={'web-01':{'status':'UP'}}):
            agent.deployment(self.req,self.current,dict(members=original),set())
        self.assertEqual(self.copy.call_args.args[1][0]['label'],'web-03')

    def test_preview_no_copy_and_mode_bound(self):
        self.req['op']='preview'
        self.assertEqual(self.deploy(),['172.24.4.13'])
        self.copy.assert_not_called()
        self.assertNotEqual(agent.plan_id(self.req,'x',b'y'),agent.plan_id({},'x',b'y'))

    def test_no_source_and_occupied(self):
        self.rows[1]['status']='DOWN'
        with self.assertRaisesRegex(ValueError,'No UP'):
            self.deploy()
        with self.assertRaisesRegex(ValueError,'fresh'):
            agent.deployment(self.req,self.current,self.group,{'172.24.4.13'})
        self.copy.assert_not_called()

    def test_identity_check(self):
        bundle=dict(checksum='hash',files={'index.html':'YQ=='})
        with patch.object(site,'guest',side_effect=[bundle,bundle]),patch.object(site,'fetch',side_effect=[b'a',b'{}']):
            with self.assertRaisesRegex(ValueError,'excluded'):
                real_provision(self.members[:1],[dict(self.members[2],label='web-03')],{})
