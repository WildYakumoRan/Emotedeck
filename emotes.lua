-- MDL3 dev.70 / Hub 0.7.5. Emit only EmoteDeck animation events.
local mod={name='EmoteDeck',version=DECK.version}
local AVATAR='content/fac_helldivers/cha_avatar/avatar_helldiver'
local ctx,engine,hub,canvas,base,lastLog
local menu,selected,last,now,ttl,notice,display
local indices,held,actor,active,request
local count=#DECK.events
local function log(msg)
    if msg~=lastLog and ctx and ctx.log then pcall(ctx.log,'EmoteDeck / '..msg) end
    lastLog=msg
end
local function get(name)
    local shared=ctx and ctx.global
    return (type(shared)=='table' and shared[name]) or nil
end
local function notify(msg)
    notice,ttl=msg,now+1.6
    log(msg)
end
local function valid(x)
    return type(x)=='number' and x==x and math.abs(x)<1000000
end

-- Use only the six controls shown in the menu. Edge state is reset on focus
-- changes, so a key held while closing chat cannot trigger a new action.
local keys={'f7','f8','f9','up','down','right'}
local function bind()
    local kb=engine.Keyboard
    if not kb or not kb.button_index then return end
    indices={}
    local limit=kb.num_buttons and (base+kb.num_buttons()) or 512
    local found={}
    for _,key in ipairs(keys) do
        local ok,id=pcall(kb.button_index,key)
        if ok and type(id)=='number' and id>=base and id<limit then
            indices[key]=id
            found[#found+1]=key
        end
    end
    log('keys / '..table.concat(found,','))
end
local function rising(key)
    local id=indices and indices[key]
    if not id then return false end
    local kb=engine.Keyboard
    local v
    if kb.button then v=kb.button(id) else v=kb.pressed(id) end
    local down=(v==true or (type(v)=='number' and v>.5))
    local edge=down and held[key]==false
    held[key]=down
    return edge
end

local yellow,white,grey,black='#FFDD46','#F3F6FC','#ABBCD0','#121A22'
local function draw()
    local msg=notice and now<ttl and notice or nil
    local view=menu and ('menu'..selected..(msg or '')) or msg or (active and 'progress')
    if not view then
        if display and canvas then canvas:clear() end
        display=nil
        return
    end
    if not canvas then
        local m=MDL3 or get('MDL3') or MDL or get('MDL')
        if not m or not m.gui or not m.gui.canvas then return end
        canvas=m.gui.canvas({layer=54})
    end
    local screen=canvas:screen()
    local x,y,w=screen.w-408,(screen.h-548)/2,350
    local function text(str,dx,dy,size,color,align)
        canvas:text(str,x+dx,y+dy,{size=size,color=color or white,align=align or 'left',valign='middle'})
    end
    canvas:begin()
    if menu then
        canvas:rect(x,y,w,548,'#0B111BF2')
        canvas:rect(x,y,5,56,yellow)
        text('表情动作',22,28,26,yellow)
        text(string.format('EMOTE  /  %02d',selected),w-20,28,16,grey,'right')
        for i=1,count do
            local row=59+45*(i-1)
            local sel=selected==i
            canvas:rect(x+10,y+row,w-20,41,sel and yellow or '#192433DE')
            text(string.format('%02d',i),22,row+20,16,sel and black or grey)
            text(DECK.labels[i],62,row+20,20,sel and black or white)
            text(string.format('%.1f s',DECK.times[i]),w-23,row+20,16,sel and black or grey,'right')
        end
        text('↑ ↓  选择       →  播放       F8  收起',20,485,17,white)
        text(msg or 'F7  重播          F9  停止',20,519,16,msg and yellow or grey)
    else
        y=screen.h*.71
        canvas:rect(x,y,w,50,'#0B111BE0')
        if msg then text(msg,18,24,18,yellow)
        else
            text(DECK.labels[active.index],18,24,20,white)
            text('F9  停止',w-18,24,16,grey,'right')
            local fill=math.max(.001,math.min(1,(now-active.start)/DECK.times[active.index]))
            canvas:rect(x,y+47,w*fill,3,yellow)
        end
    end
    canvas:finish()
    display=view
end
local function render()
    local ok,why=pcall(draw)
    if not ok then
        if canvas then pcall(function()canvas:destroy()end) end
        canvas,display=nil,nil
        log('GUI / '..tostring(why))
    end
end

local function live(a)
    if not a or not a.unit then return false end
    for _,w in pairs(engine.Application.worlds()) do
        if w==a.world then
            return engine.Unit.alive(a.unit) and engine.Unit.has_animation_state_machine(a.unit)
        end
    end
    return false
end
local function layer(unit)
    local function read(...)
        if select('#',...)~=31 then return nil end
        local state=select(9,...)
        if valid(state) then return state-base end
    end
    return read(engine.Unit.animation_get_state(unit))
end
local function emit(unit,event)
    local ok,has=pcall(engine.Unit.has_animation_event,unit,event)
    if ok and has then return pcall(engine.Unit.animation_event,unit,event) end
    return false
end
-- Emit one of the game's own named emote events (DECK.sync). The modified
-- graph routes it to the same custom state here and, through the game's
-- existing emote synchronisation, on every peer whose pack is the same.
-- The engine's has_animation_event/animation_event take the event NAME as a
-- string: passing a number crashes the native binding, so only strings go in.
-- If the carrier is unavailable, fall back to the private local event.
local function trigger(unit,index)
    local event=DECK.sync and DECK.sync[index]
    if type(event)=='string' and emit(unit,event) then return 'sync' end
    if emit(unit,DECK.events[index]) then return 'local' end
    return nil
end
local function stop()
    local owned=active
    active=nil
    if owned and live(actor) then
        emit(actor.unit,DECK.stop)
    end
end
local function clear(restore)
    if restore and active then pcall(stop) end
    actor,active,request,notice,menu=nil,nil,nil,nil,false
    held={}
end
local function distance(unit,p)
    local x,y,z=engine.Vector3.to_elements(engine.Unit.world_position(unit,base))
    if not (valid(x) and valid(y) and valid(z)) then return math.huge end
    return (x-p.x)^2+(y-p.y)^2+(z-p.z)^2
end
local function locate(p)
    local unit,world,best,second=nil,nil,math.huge,math.huge
    for _,w in pairs(engine.Application.worlds()) do
        for _,u in pairs(engine.World.units_by_resource(w,AVATAR) or {}) do
            if engine.Unit.alive(u) and engine.Unit.has_animation_state_machine(u) then
                local d=p and math.sqrt(distance(u,p)) or 0
                if d<best then
                    unit,world,second,best=u,w,best,d
                elseif d<second then second=d end
            end
        end
    end
    if not unit or best>2 then return nil,nil,'未找到本机角色' end
    if second-best<.25 then return nil,nil,'多个角色位置重叠' end
    if p and hub.players then
        for _,other in pairs(hub.players() or {}) do
            local q=other.position
            if other.is_local==false and q and valid(q.x) and valid(q.y) and valid(q.z)
              and distance(unit,q)<=(best+.25)^2 then return nil,nil,'多个角色位置重叠' end
        end
    end
    return unit,world
end
local function session(D,m)
    if not m or not valid(m.epoch) then return nil,nil,'等待场景数据' end
    local aim=D.aim and D.aim()
    if aim and aim.frozen then return nil,nil,'输入已冻结',true end
    if aim and aim.aiming then return nil,nil,'请先结束瞄准',true end
    if m.in_mission==false then
        local lobby=D.lobby and D.lobby()
        if not (lobby and lobby.props and lobby.props.phase=='ship' and lobby.members) then
            return nil,nil,'等待舰桥数据'
        end
        local count,owner=0,nil
        for _,member in pairs(lobby.members) do
            count=count+1
            if member.is_local then owner=member end
        end
        if not owner then return nil,nil,'等待本机成员信息' end
        if count==1 and owner.is_host then return 'ship/'..m.epoch,nil end
    elseif m.in_mission~=true then return nil,nil,'等待场景切换' end
    local me,age=D.player()
    if not me then return nil,nil,'等待本机玩家数据' end
    if me.is_local~=true then return nil,nil,'等待本机身份确认' end
    if m.in_mission and me.life~='alive' then return nil,nil,'角色尚未存活',true end
    if not valid(age) or age<0 or age>.16 then return nil,nil,'等待玩家数据刷新' end
    local p=me.position
    if not p or not (valid(p.x) and valid(p.y) and valid(p.z)) then
        return nil,nil,'等待本机位置更新'
    end
    if not m.in_mission then return 'crew/'..m.epoch..'/'..tostring(me.unit),p end
    if type(me.entity)~='number' or type(me.unit)~='number' or not me.peer or me.slot==nil then
        return nil,nil,'等待角色身份更新'
    end
    if not aim or aim.avatar~=me.entity then return nil,nil,'等待视角同步' end
    return table.concat({m.epoch,me.entity,me.unit,tostring(me.peer),me.slot},'/'),p
end
local function play(index,id)
    if active then stop() end
    actor=nil
    request={index=index,id=id,deadline=now+DECK.times[index]}
    menu,notice=false,nil
end
local function poll(id,p)
    if active then
        if not actor or actor.id~=id or not live(actor) then clear(false);return end
        if p and distance(actor.unit,p)>4 then clear(true);return end
        if now+1e-6>=active.finish then stop();return end
        -- State reads are optional. Only a confirmed departure ends playback early.
        local ok,state=pcall(layer,actor.unit)
        if ok and state~=nil then
            if state==DECK.first+active.index-1 then
                if not active.confirmed then
                    active.confirmed=true
                    log('state confirmed / '..state..' / '..DECK.labels[active.index])
                end
            elseif active.confirmed then
                active=nil
            end
        end
        return
    end
    if not request then return end
    if request.id~=id then clear(false);return end
    if now>=request.deadline then
        notify(request.reason or '未找到本机角色')
        request=nil
        return
    end
    local u,w,reason=locate(p)
    if not u then
        if not request.reason then log('waiting / '..reason) end
        request.reason=reason
        return
    end
    local index=request.index
    request=nil
    local how=trigger(u,index)
    if how then
        actor={unit=u,world=w,id=id}
        active={index=index,start=now,finish=now+DECK.times[index]}
        last=index
        log('requested / '..DECK.labels[index]..' / '..DECK.times[index]..'s / '..how)
    else
        notify('缺少表情事件，请检查部署')
    end
end
local function tick(dt)
    now=now+(valid(dt) and math.max(0,dt) or 0)
    local D=HD2Data or get('HD2Data')
    if D~=hub then clear(true);hub=D end
    if not D or not D.ready() then clear(true);log('waiting for Data Hub');return end
    local build=D.build()
    if not build or build.status~='matched' or tostring(build.build)~=DECK.build or build.key~=DECK.key then
        clear(true);log('waiting for build '..DECK.build);return
    end
    if engine.Window and engine.Window.has_focus and not engine.Window.has_focus() then clear(true);return end
    if not indices then bind() end
    local replay,toggle,cancel=rising('f7'),rising('f8'),rising('f9')
    local up,down,right=rising('up'),rising('down'),rising('right')
    if cancel then
        request=nil
        stop()
        menu,notice=false,nil
        return
    end
    local choice
    if toggle then
        menu=not menu
        notice=nil
    elseif replay then choice=last
    elseif menu then
        if up then selected=(selected-2)%count+1
        elseif down then selected=selected%count+1
        elseif right then choice=selected end
    end
    if not (choice or active or request) then return end
    local got,m=pcall(D.mission)
    if not got then m=nil end
    local scope=m and valid(m.epoch) and m.in_mission~=nil and (m.epoch..'/'..tostring(m.in_mission))
    local ok,id,p,reason,blocked=pcall(session,D,m)
    if not ok then log('session / '..tostring(id));id=nil;reason='等待数据接口恢复' end
    if blocked then
        if active then stop() end
        actor,request=nil,nil
        if choice then notify(reason) end
        return
    end
    if choice then play(choice,id) end
    if request and scope then
        if request.scope and request.scope~=scope then request=nil;return end
        request.scope=scope
    end
    if not id then
        if active then
            active.gap=active.gap or now
            if now>=active.finish or now-active.gap>=.5 then stop() end
        elseif request then
            if request.reason~=reason then log('waiting / '..reason) end
            request.reason=reason
            if now>=request.deadline then request=nil;notify(reason)
            else notice,ttl=reason..' · F9 取消',now+.2 end
        end
        return
    end
    if active then active.gap=nil end
    if actor and actor.id~=id then actor,active,request=nil,nil,nil;return end
    if request then
        request.id=request.id or id
        notice=nil
    end
    poll(id,p)
end
function mod.on_enable(context)
    ctx=context
    engine=stingray or get('stingray')
    lastLog,hub,indices,base=nil,nil,nil,nil
    now,selected,last,ttl=0,1,1,0
    clear(false)
    if engine then base=engine.Script.index_offset() end
    log('enabled / '..DECK.version..' / '..DECK.build)
end
function mod.on_update(context,dt)
    if not ctx or not engine or (base~=0 and base~=1) then return end
    local ok,why=pcall(tick,dt)
    if not ok then clear(true);log('error / '..tostring(why)) end
    render()
end
function mod.on_disable()
    clear(true)
    if canvas then pcall(function()canvas:destroy()end) end
    ctx,engine,hub,canvas,display=nil,nil,nil,nil,nil
end
mod.on_shutdown=mod.on_disable
return mod
