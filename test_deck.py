"""Replay the shipped Lua code and inspect both installed-build graphs."""
import json
import struct
import unittest
import zipfile
from lupa.lua51 import LuaRuntime

import deck
from deck import routes as r

SIM=r"""
frames=0;events={};log={};layer=0;offset=1;alive=true;ready=true;matched=true
aim={aiming=false,frozen=false,avatar=5000001}
me={entity=5000001,unit=6,peer='owner',is_local=true,life='alive',slot=0,position={x=0,y=2,z=1}}
avatar={position=me.position};other={position={x=0,y=2.5,z=1}};units={avatar}
world={};worlds={world};down={};age=0;focus=true;mission=true;epoch=0
members={{is_local=true,is_host=true}}
HD2Data={
 build=function()return {key='6B1875F4:0356E000:6B18354F',build='27243501',status=matched and 'matched' or 'unknown'}end,
 ready=function()return ready end,player=function()return me,age end,aim=function()return aim end,
 mission=function()return {in_mission=mission,epoch=epoch,now=frames/20}end,
 lobby=function()return{members=members,props={phase='ship'}}end
}
local keys={'f7','f8','f9','up','down','right'}
stingray={
 Application={worlds=function()return worlds end},
 World={units_by_resource=function(w,name)assert(name=='content/fac_helldivers/cha_avatar/avatar_helldiver');return units end},
 Script={index_offset=function()return offset end},
 Window={has_focus=function()return focus end},
 Keyboard={
  num_buttons=function()return 255 end,
  button_index=function(name)for i,k in ipairs(keys)do if name==k then return i end end end,
  button=function(n)return down[keys[n]] and 1 or 0 end
 },
 Vector3={to_elements=function(v)return v.x,v.y,v.z end},
 Unit={
   alive=function()return alive end,has_animation_state_machine=function()return true end,
   world_position=function(u,i)assert(offset==i);return u.position end,
   animation_get_state=function(u)
      local l={};for i=1,31 do l[i]=offset end
      l[9]=layer+offset;return unpack(l)
   end,
   has_animation_event=function(u,s)
      if type(s)=='number' and no_sync then return false end
      return not missing
   end,
   animation_event=function(u,s)
       assert(u==avatar)
       if type(s)=='number' then
           local n
           for i,v in ipairs(sync_events or {})do if v==s then n=i end end
           assert(n,'unknown sync event '..tostring(s))
           events[#events+1]='sync'..n
           if not ignore then layer=first+n-1 end
       else
           local name=s:match('^emotedeck_27243501_(.*)$')
           events[#events+1]=name
           if not ignore then layer=name=='stop' and 0 or first+tonumber(name)-1 end
       end
   end
 }
}
canvas={
 screen=function()return{w=1920,h=1080}end,
 begin=function()labels={}end,
 rect=function(_,x,y,w,h,c)assert(x>=0 and y>=0 and w>0 and h>0)end,
 text=function(_,s,x,y,opts)labels[#labels+1]=s end,
 finish=function()visible=true end,
 clear=function()visible=false end,
 destroy=function()destroyed=true end
}
MDL3={gui={canvas=function(opt)return canvas end}}
ctx={log=function(s)log[#log+1]=s end}
function step(n)
  for i=1,(n or 1) do
    frames=frames+1
    mod.on_update(ctx,.05)
    local joined=table.concat(log,'|')
    assert(not joined:find('error /') and not joined:find('GUI /'),joined)
  end
end
function press(k,n)down[k]=true;step(n);down[k]=false;step()end
function start()mod.on_enable(ctx);step(2)end
"""

def unpack(combined):
    with zipfile.ZipFile(deck.package(combined)) as z:
        items=deck.read_patch(z.read(deck.ASSET))
        info=json.loads(z.read('build-report.json'))
        project=json.loads(z.read('motion-project.json'))
    body=items[deck.legacy.resource_hash(r.OWNER),deck.legacy.LUA_TYPE]
    return items,body,info,project


class PackageTests(unittest.TestCase):
    def test_graph_and_embedded_scripts(self):
        base,names,rig,checks=deck.reb.current_inputs()
        for combined in (False,True):
            items,body,info,project=unpack(combined)
            if combined:
                self.assertIn((deck.legacy.resource_hash('mods/local/skyhop'),deck.legacy.LUA_TYPE),items)
                self.assertTrue(all((deck.legacy.resource_hash(c),deck.na.ANIM_TYPE) in items for c in deck.na.CLIPS))
                base=deck.sky.graph.build_graph(base,names,deck.flow()['gameplay'])
            rebuilt,first=r.build(base,names)
            self.assertEqual(rebuilt,items[deck.reb.GRAPH])
            self.assertEqual((body,info['script']),deck.script(deck.bound(project),first))
            self.assertEqual(len(project['actions']),r.SLOTS)
            for i,key in enumerate(r.RESOURCES):
                clip=items[key,deck.na.ANIM_TYPE]
                self.assertEqual(info['clips'][i]['sha256'],deck.reb.digest(clip))
                self.assertEqual(len(deck.streams(clip,91)),2)
            self.assertEqual(len(list(r.records(rebuilt))),first+r.SLOTS)
            self.assertEqual(first,392 if combined else 380)

    def test_slot_assignment(self):
        project=unpack(False)[-1]
        a,b=project['actions'][:2]
        a['slot'],b['slot']=b['slot'],a['slot']
        self.assertEqual(deck.bound(project)[0],b)
        for bad in [1,0,10,True,'2']:
            a['slot']=bad
            with self.assertRaises(ValueError):
                deck.bound(project)

    def test_native_sync_routes(self):
        """The nine native emote events drive our states on every record."""
        base,names,rig,checks=deck.reb.current_inputs()
        graph,first=r.build(base,names)
        self.assertEqual(r.event_ids(graph),sorted(r.event_ids(base)+
            [r.graph.thin(e) for e in r.PLAY+[r.STOP,r.DONE]]))
        records=r.records(graph)
        self.assertEqual(len(records),first+r.SLOTS)
        self.assertEqual(len(set(r.VICTORY_EVENTS)),26)
        self.assertTrue(set(r.SYNC).issubset(r.event_ids(base)))
        self.assertTrue(set(r.SYNC).isdisjoint({r.graph.thin(e) for e in r.PLAY+[r.STOP,r.DONE]}))
        for i,event in enumerate(r.SYNC):
            for rec in records:
                slot=r.graph.events(rec)[event]
                self.assertGreaterEqual(slot,0)
                self.assertEqual(r.graph.links(rec)[slot][0],first+i)
        for i,key in enumerate(r.PLAY):
            for rec in records:
                slot=r.graph.events(rec)[r.graph.thin(key)]
                self.assertEqual(r.graph.links(rec)[slot][0],first+i)


class RuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packages=[]
        for mode in (False,True):
            _,body,meta,_=unpack(mode)
            cls.packages.append((body[8:],meta['script']['first'],meta['script']['sync']))

    def simulate(self,code,expected):
        for source,first,sync in self.packages:
            for offset in (0,1):
                with self.subTest(first=first,offset=offset):
                    vm=LuaRuntime()
                    vm.execute(SIM)
                    vm.globals().mod=vm.execute(source)
                    vm.globals().offset=offset
                    vm.globals().first=first
                    vm.globals().sync_events=vm.table(*sync)
                    vm.execute(code)
                    self.assertEqual(vm.eval("table.concat(events,',')"),expected)

    def test_navigation_and_stop(self):
        self.simulate("""
          start();press('f8');assert(visible and #labels>=27)
          press('up',4);press('right');step();assert(layer==first+8)
          press('f9');assert(not visible and layer==0)
          press('f8');press('down');press('right');step()
          mod.on_shutdown();assert(destroyed)
        """,'sync9,stop,sync1,stop')

    def test_play_all_nine(self):
        self.simulate("""
          start()
          for n=1,9 do
            press('f8')
            if n>1 then press('down')end
            press('right');step()
            assert(layer==first+n-1)
            layer=0;step();assert(not visible)
          end
        """,'sync1,sync2,sync3,sync4,sync5,sync6,sync7,sync8,sync9')

    def test_replay_and_timeout(self):
        self.simulate("start();press('f8');press('down');press('right');step(8);press('f7',5);step(90)",
                      'sync2,stop,sync2,stop')

    def test_native_or_skyhop_interruption(self):
        self.simulate("start();press('f7');step();layer=354;step();press('f9');mod.on_disable()",'sync1')
        self.simulate("start();layer=381;press('f7');assert(layer==first);press('f9')",'sync1,stop')
        self.simulate("start();layer=188;press('f7');step(2);layer=0;step(4)",'sync1')

    def test_inactive(self):
        for reason in ("age=.2","ready=false","matched=false","aim.frozen=true",
                       "aim.aiming=true","aim.avatar=5","me.life='dead'","me.is_local=false",
                       "units={avatar,avatar}","focus=false","missing=true","alive=false",
                       "HD2Data.players=function()return {me,{is_local=false,position=me.position}} end",
                       "mission=false;members[2]={};me.position=nil","mission=false;units={avatar,other}"):
            self.simulate("start();"+reason+";press('f7');step(15)","")

    def test_session_gaps(self):
        self.simulate("start();age=.3;press('f7');step(21);age=0;step();assert(layer==first);age=.4;step(4);age=0;step();press('f9')","sync1,stop")
        self.simulate("start();age=.3;press('f7');press('f9');age=0;step()","")
        self.simulate("start();age=.3;press('f7');epoch=2;age=0;step()","")
        self.simulate("mission=false;members[2]={};start();age=.3;press('f7');step(22);age=0;step();press('f9')","sync1,stop")
        self.simulate("start();aim.frozen=true;press('f7');aim.frozen=false;step()","")

    def test_crew_menu(self):
        self.simulate("mission=false;start();members[2]={};units={other,avatar};press('f8');assert(visible);press('right');press('f9')","sync1,stop")
        self.simulate("mission=false;members={{is_host=true},{is_local=true}};units={other,avatar};start();press('f8');assert(visible);press('right');press('f9')","sync1,stop")
        self.simulate("mission=false;members[2]={};me.position=nil;start();press('f8');assert(visible);press('right');assert(visible);press('f9');assert(not visible)","")

    def test_ship_and_focus(self):
        self.simulate("mission=false;start();press('f7');step(2);focus=false;step()",'sync1,stop')
        self.simulate("start();aim.frozen=true;down.f7=true;step();aim.frozen=false;step(2)","")

    def test_ownership_lifetime(self):
        self.simulate("start();press('f7');step();epoch=1;step();mod.on_disable()","sync1")
        self.simulate("start();press('f7');step();worlds={};mod.on_disable()","sync1")
        self.simulate("start();press('f7');step();aim.aiming=true;step()","sync1,stop")
        self.simulate("start();press('f7');step();me.unit=77;step();mod.on_disable()","sync1")

    def test_first_frame_and_delayed_state(self):
        self.simulate("start();units={};down.f7=true;step();press('f9');units={avatar};step(20)","")
        self.simulate("start();ignore=true;press('f7');step(2);layer=first;step();ignore=false;press('f9')",
                      "sync1,stop")
        self.simulate("start();ignore=true;press('f7');step(8);assert(visible);mod.on_disable()","sync1,stop")

    def test_force_and_duration(self):
        self.simulate("start();units={avatar,other};layer=188;down.f7=true;step();assert(layer==first);step(50);assert(visible);step();assert(not visible);press('f9')","sync1,stop")
        self.simulate("start();units={};press('f7');step(20);units={avatar};step();assert(layer==first);step(50);assert(visible);step();assert(not visible)","sync1,stop")
        self.simulate("start();units={};press('f7');step(52);units={avatar};step()","")
        self.simulate("start();stingray.Unit.animation_get_state=nil;layer=55;press('f7');step(10);press('f9');step(55)","sync1,stop")

    def test_local_fallback_without_sync_event(self):
        self.simulate("start();no_sync=true;press('f7');step();assert(layer==first);press('f9')","1,stop")

    def test_ctx_global_fallback(self):
        self.simulate("""
            ctx.global={HD2Data=HD2Data,stingray=stingray,MDL3=MDL3}
            HD2Data=nil;stingray=nil;MDL3=nil
            start();press('f8');press('right');step();mod.on_disable()
        ""","sync1,stop")


if __name__=='__main__':
    unittest.main()
