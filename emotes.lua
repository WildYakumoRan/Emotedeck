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
    if engine.Unit.has_animation_event(unit,event) then
        engine.Unit.animation_event(unit,event)
        return true
    end
    return false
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
local function session(D)
    local m=D.mission()
    if not m or not valid(m.epoch) then return end
    if m.in_mission==true then
        local me,age=D.player()
        local aim=D.aim()
        local p=me and me.position
        if not p or not (valid(p.x) and valid(p.y) and valid(p.z)) or not valid(age) or age<0 or age>.16
          or me.is_local~=true or me.life~='alive' or type(me.entity)~='number' or type(me.unit)~='number'
          or not me.peer or me.slot==nil or not aim or aim.avatar~=me.entity
          or aim.frozen~=false or aim.aiming~=false then return end
        return table.concat({m.epoch,me.entity,me.unit,tostring(me.peer),me.slot},'/'),p
    end
    if m.in_mission==false and D.lobby then
        local lobby=D.lobby()
        local members=lobby and lobby.members
        if lobby and lobby.props and lobby.props.phase=='ship' and members and #members==1
          and members[1].is_local==true and members[1].is_host==true then
            local aim=D.aim and D.aim()
            if aim and (aim.frozen or aim.aiming) then return end
            return 'ship/'..m.epoch,nil
        end
    end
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
    if emit(u,DECK.events[index]) then
        actor={unit=u,world=w,id=id}
        active={index=index,start=now,finish=now+DECK.times[index]}
        last=index
        log('requested / '..DECK.labels[index]..' / '..DECK.times[index]..'s')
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
    local id,p=session(D)
    if not id then clear(true);return end
    if actor and actor.id~=id then clear(false) end
    if not indices then bind() end
    local replay,toggle,cancel=rising('f7'),rising('f8'),rising('f9')
    local up,down,right=rising('up'),rising('down'),rising('right')
    if cancel then
        request=nil
        stop()
        menu,notice=false,nil
    elseif toggle then
        menu=not menu
        notice=nil
    elseif replay then play(last,id)
    elseif menu then
        if up then selected=(selected-2)%count+1
        elseif down then selected=selected%count+1
        elseif right then play(selected,id) end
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
