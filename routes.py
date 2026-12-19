"""Add named, non-looping events to the installed avatar's action layer."""
import struct

import mdl_graph as graph
from build import resource_hash
from build_animation_rebase import inspect_masks
from native_assets import put, u

OWNER = 'mods/local/emotedeck'
SLOTS = 9
PREFIX = 'emotedeck_27243501_'
PLAY = [PREFIX + str(i) for i in range(1, SLOTS+1)]
STOP, DONE = PREFIX+'stop', PREFIX+'end'
RESOURCES = [resource_hash(f'{OWNER}/gesture_{i}') for i in range(1, SLOTS+1)]
STATES = [resource_hash(f'emotedeck/gesture_{i}') for i in range(1, SLOTS+1)]

# The game's network layer encodes animation events as a 13-bit index into a
# native network animation dictionary (4,119 entries on Steam 27243501) and
# sends rpc_animation_event_broadcast (0xD1FB45A4: entity, animation_event,
# bool). Our own event hashes are not in that dictionary, so the game never
# puts them on the wire. The emote / victory-pose start events below are the
# game's own: they are the start_event column (+8) of the 26-row
# SelectableVictoryPose table in game.dll, and 25 of them are mapped by every
# record of the stock avatar graph to their vanilla victory state. Routing
# nine of them to our custom states makes the game's existing emote sync
# carry EmoteDeck: the sender fires the native event (F8 menu) and a modded
# peer, whose graph has the same redirect, lands in the same custom state.
# Teammates need the same animation pack (clips + graph): the event carries
# no animation data. Row 25 (0x2106E2E4) is not referenced by the stock graph.
VICTORY_EVENTS = (
    0x034EC49E, 0x94DEDEF4, 0x9F9E8C2B, 0x92B529B6, 0x144C603B, 0x84BD1C7E,
    0x278778C1, 0x30B96547, 0x1197E67B, 0xAB7AC032, 0x7416066C, 0x8333F778,
    0x6784AB6F, 0x9F8D77FA, 0xE8998D4F, 0x48F50F7D, 0xF202B0C3, 0x35F768E5,
    0x5626E251, 0xC8751B6F, 0xE548176E, 0x6E20613A, 0xFCD48577, 0xB27A17AB,
    0x0942EB3A, 0x2106E2E4,
)
SYNC = VICTORY_EVENTS[:SLOTS]
TEMPLATE = 188
UPPER = {'spine1','spine2','chest','neck','head'} | {
    s+'_'+part for s in ('l','r') for part in (
        'clavicle','shoulder','shoulder_twist','shoulderarmour','elbow','hand','hand_twist')
} | {f'{s}_{finger}_finger{i}' for s in ('l','r')
     for finger in ('thumb','index','middle','ring','pinky') for i in (1,2,3)}


def event_ids(data):
    return list(struct.unpack_from(f'<{u(data,12)}I', data, u(data,16)))


def records(data):
    layer = graph.layer8(data)
    count = u(data,layer+8)
    offsets = [layer+i for i in struct.unpack_from(f'<{count}I', data, layer+12)]
    groups = u(data,8)
    next_layer = groups+u(data,groups+4+9*4)
    # SkyHop relocates its action layer to just before the masks.
    offsets.append(next_layer if next_layer>layer else u(data,32))
    if not all(a<b for a,b in zip(offsets,offsets[1:])):
        raise ValueError('Unexpected layer boundaries')
    return [data[a:b] for a,b in zip(offsets,offsets[1:])]


def extend(old, routes, redirects=()):
    """Retain the game's signed alias indices and conditional link tables.

    ``redirects`` is a sequence of (event hash, target state index) pairs for
    events that already exist in the record. Only the link destination changes;
    the event hash and its blend time stay the game's own.
    """
    events = bytearray(graph.rows(old,40,8))
    links = bytearray(graph.rows(old,48,16))
    rec = bytearray(old)
    for name,index,fade in routes:
        events.extend(struct.pack('<Ii', graph.thin(name), len(links)//16))
        links.extend(struct.pack('<IfII', index,fade,0,0))
    for event,index in redirects:
        slots=[i for i,(name,slot) in enumerate(struct.iter_unpack('<Ii',events)) if name==event]
        if len(slots)!=1:
            raise ValueError('Bridged event must exist exactly once in the record')
        slot=struct.unpack_from('<i',events,slots[0]*8+4)[0]
        fade=struct.unpack_from('<f',links,slot*16+4)[0]
        struct.pack_into('<IfII',links,slot*16,index,fade,0,0)
    for at,blob,stride in [(40,events,8),(48,links,16)]:
        struct.pack_into('<II',rec,at,len(blob)//stride,len(rec))
        rec.extend(blob)
    rec.extend(bytes(-len(rec)%8))
    return rec


LOWER = {'boss','hips'} | {s+'_'+n for s in ('l','r') for n in ('thigh','knee','foot','ball','toe')}

def build(base, names, modes=None):
    modes=modes or ['full']*SLOTS
    if len(modes)!=SLOTS or not set(modes)<={'full','upper'}:
        raise ValueError('表情身体范围无效')
    stock = records(base)
    first = len(stock)
    source = stock[TEMPLATE]
    if (first not in (380,392) or len(names)!=91 or not UPPER.issubset(names)
            or struct.unpack_from('<Q',source)[0]!=0xf0b9bd9d16f39892 or u(source,12)!=1):
        raise ValueError('角色动作图或骨架不匹配')
    ids = sorted(event_ids(base)+[graph.thin(e) for e in PLAY+[STOP,DONE]])
    if len(set(ids))!=len(ids):
        raise ValueError('动画事件哈希冲突')
    if len(set(SYNC))!=SLOTS or not set(SYNC).issubset(event_ids(base)):
        raise ValueError('找不到可复用的原生网络表情事件')
    masks = list(inspect_masks(base,len(names)))
    full = struct.pack('<91f',*(float(n in UPPER|LOWER) for n in names))
    overlay = struct.pack('<91f',*(float(n in UPPER) for n in names))
    start = graph.layer8(base)
    layer = bytearray(base[start:start+8])
    layer.extend(struct.pack('<I', first+SLOTS)+bytes(4*(first+SLOTS)))

    def append(i, rec):
        layer.extend(bytes(-len(layer)%8))
        put(layer,12+i*4,len(layer))
        layer.extend(rec)

    entry = [(key,first+i,.06) for i,key in enumerate(PLAY)]
    exits = [(STOP,0,0.),(DONE,0,0.)]
    # Re-point the nine native emote events at our states on every record of
    # layer 8. In the stock graph each such event is mapped by all records to
    # its single vanilla victory state (the game's global emote trigger).
    sync = [(key,first+i) for i,key in enumerate(SYNC)]
    for i,old in enumerate(stock):
        append(i,extend(old,entry,sync))
    for j in range(SLOTS):
        rec = extend(source,exits+entry,sync)
        struct.pack_into('<Q',rec,0,STATES[j])
        struct.pack_into('<Q',rec,u(rec,16),RESOURCES[j])
        put(rec,32,0)
        struct.pack_into('<If',rec,72,graph.thin(DONE),0.)
        put(rec,108,len(masks)+int(modes[j]=='full'))
        append(first+j,rec)

    out = bytearray(base)
    def align():
        out.extend(bytes(-len(out)%16))
    align()
    group = u(out,8)
    put(out,group+4+8*4,len(out)-group)
    out.extend(layer)
    align()
    put(out,28,len(masks)+2)
    put(out,32,len(out))
    table = masks+[overlay,full]
    out.extend(struct.pack('<I',len(table)))
    for i in range(len(table)):
        out.extend(struct.pack('<I',4+4*len(table)+i*(4+91*4)))
    for m in table:
        out.extend(struct.pack('<I',91)+m)
    align()
    put(out,12,len(ids))
    put(out,16,len(out))
    out.extend(struct.pack(f'<{len(ids)}I',*ids))
    align()

    # Only the lookup tables and layer 8's pointer in the pre-existing data change.
    copy = bytearray(out[:len(base)])
    for at in (group+36,12,16,28,32):
        put(copy,at,u(base,at))
    assert copy==base and event_ids(out)==ids
    assert list(inspect_masks(out,91))==table
    all_records = records(out)
    assert len(all_records)==first+SLOTS
    for i,rec in enumerate(all_records):
        old = stock[i] if i<first else source
        expected = entry if i<first else exits+entry
        events,links = graph.events(rec),graph.links(rec)
        assert graph.events(old).items() <= events.items() and len(events)==u(old,40)+len(expected)
        assert len(links)==u(old,48)+len(expected)
        old_links=graph.links(old)
        for name,slot in graph.events(old).items():
            if slot<0:
                # Signed native alias entries have no link row (see extend()).
                continue
            actual,fade,a,b=links[slot]
            _,old_fade,oa,ob=old_links[slot]
            assert abs(fade-old_fade)<1e-6 and (a,b)==(oa,ob)
            if name in dict(sync):
                assert actual==dict(sync)[name]
            else:
                assert actual==old_links[slot][0]
        for name,target,fade in expected:
            actual,duration,a,b=links[events[graph.thin(name)]]
            assert actual==target and abs(duration-fade)<1e-6 and (a,b)==(0,0)
        if i<first:
            assert rec[:40]==old[:40] and rec[56:len(old)]==old[56:]
        else:
            assert u(rec,76)==0 and u(rec,108)==len(masks)+int(modes[i-first]=='full') and u(rec,32)==0 and u(rec,72)==graph.thin(DONE)
            assert struct.unpack_from('<Q',rec)[0]==STATES[i-first]
            assert struct.unpack_from('<Q',rec,u(rec,16))[0]==RESOURCES[i-first]
    return bytes(out),first
