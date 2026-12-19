# EmoteDeck 联机同步：实现、崩溃根因与修正（2026-12-19）

## 当前候选包

- `exports/EmoteDeck-sync2-20261219-234421-c5ed6062.zip`：按当前工程导出的 **v2 联机同步包**（graph `263f10c8…`）。
- `release/EmoteDeck-R8-Live-MacDonaLd3/`：整套 R8 发布（编辑器 + runtime + `Mods/EmoteDeck-1.2.5-MacDonaLd3.zip`，同一 graph/同步逻辑）。
- 待做：两台机器同一房间实机验证（见文末）。

## EmoteDeck 是什么

- `avatar_helldiver` 动画状态机的补丁：layer 8 追加 9 个状态（solo 380→389、联合图 392→401），每个状态绑定
  一个 91 根标准骨骼的自制 `.animation` 片段；没有新模型/贴图/声音。
- `emotes.lua`（MDL3 addon）：轮询 F7/F8/F9/方向键与 HD2Data Hub 数据，定位本机角色后调用
  `stingray.Unit.animation_event(unit, <事件名>)`；F9 发 `..._stop`。
- 编辑器（动捕、关键帧、导出）负责生成状态机补丁与片段。

## 为什么原版队友看不到

1. `Unit.animation_event` 只改本机该单位的动画状态机；原 EmoteDeck 没发过网络消息。
2. 它自造的 `emotedeck_27243501_N` 事件哈希不在游戏网络动画字典里，游戏不会把它上线。
3. 队友没有同一份自定义片段与改过的 graph。

## v1 尝试为何在舰桥崩溃（已定位）

v1 把游戏原生胜利姿势的 9 个 `start_event` 重定向到自定义状态，并在 Lua 里用**数值哈希**调用
`Unit.has_animation_event(unit, number)`。实测在舰桥一按就崩，MDL.log 停在
`EmoteDeck / waiting / 等待舰桥数据`（下个 tick 数据有效后就会 emit），无 Lua 报错。

- 游戏崩溃转储：`%APPDATA%\Arrowhead\Helldivers2\crash_data\reports\219bb163-9442-4372-abc4-552a7aecbafa.dmp`
  （23:24:41，本地时间）。解析结果：`0xC0000005` 读地址 `0x4`，`rip = helldivers2.exe+0x3F0A69`，`rax = 0`。
- 解密 `helldivers2.exe`（THEIA，密钥见 kernel-research 文档，产物 sha256 `20180661…fe4`）后反汇编该处：
  这是 `Unit.has_animation_event` 的参数解析。第 2 个参数只接受
  `LUA_TSTRING`(tt=4，按字符串哈希)、`LUA_TLIGHTUSERDATA`(tt=2，读 `[ptr+4]`)、
  `LUA_TUSERDATA`(tt=7，读 `[[ud]+0x28+4]`) 或特制 lightuserdata；其它类型（包括**数字**）走默认分支
  `rax = rdi(=0)` → `mov esi, [rax+4]` → 空指针读 → 原生崩溃。`pcall` 拦不住。
- 结论：**引擎的动画事件接口只认事件名字符串（或对应 userdata），不能传数字哈希**。v1 的崩溃不是
  graph 重定向触发，而是数字实参在绑定层就崩了。

## v2 修正：用「有名字的原生表情事件」当载体，并且只传字符串

原版 `avatar.state_machine` 的全局事件表里有一批**有名字的**表情事件（名字来自
`filediver-thinhashes.txt`，用与 graph 相同的 `thin(name)` 哈希校验），原版 layer-8 里大多被全部
380 条记录映射到各自原版表情状态：

| 载体事件名 | 哈希 | 原版目标状态 | 原版出现记录数 |
| --- | --- | --- | --- |
| `emote_boom` | 0x1cdaafe9 | 58 | 380 |
| `emote_taunt` | 0xe39468cd | 106 | 380 |
| `emote_draw` | 0x11db7e96 | 59 | 380 |
| `emote_stoic` | 0x479f81 | 98 | 380 |
| `emote_pushup` | 0x1e8eced | 87 | 380 |
| `emote_pushup_onehand` | 0xbd566282 | 88 | 380 |
| `action_wave_01` | 0xd60f13ac | 176 | 380 |
| `emote_march` | 0x7e9e0276 | 79 | 379（记录 82 缺） |
| `emote_march_saber` | 0xa7d2f0b1 | 80 | 379（记录 82 缺） |

改动（`routes.py`、`deck.py`、`emotes.lua`）：

- `routes.SYNC_EVENT_NAMES` 为这 9 个名字（字符串），`SYNC` 为它们的 thin 哈希。
- `routes.build()`：对这 9 个事件，把 layer-8 全部记录（以及 9 条自定义记录）里的 link 目标改到
  `first+i`（保留原 fade、原 a/b 字段；没出现的 2 条 march 事件在记录 82 补一条 0.2 淡入的新路由）；
  全局事件表不变；旧记录逐项校验。**没有使用任何数值事件哈希。**
- `deck.script()` 的 `DECK.sync = routes.SYNC_EVENT_NAMES`（字符串数组）。
- `emotes.lua`：`trigger(unit,index)` 仅当 `type(event)=='string'` 时调
  `has_animation_event(unit, "emote_x")`，成立后 `animation_event(unit, "emote_x")`；成功日志
  `requested / … / sync`。失败才退回私有事件（`… / local`，仅本机）。`emit` 用 `pcall` 包住。
- 逻辑与 v1 相同：游戏自己的表情事件按名称发出 → 改过的 graph 路由到自定义状态 → 游戏网络层用其
  原生表情同步通道把事件送到队友端 → 队友端同一 graph 路由到同一状态。

## 离线验证

- `python -m unittest test_deck`：16 项通过，含 `test_native_sync_routes`（全部 389 条 layer-8 记录对 9 个
  载体事件都指向 `first+i`，原有自定义事件路由不变）与 `test_local_fallback_without_sync_event`。
- v2 导出包：`script.sync` 为 9 个名字；`first=380`；9 段 clip 与 21:01 导出逐字节相同；graph
  `263f10c8a03f46d9…`。

## 仍需实机确认（两台机器同一房间）

1. 本机按 F8 播放：日志应出现 `EmoteDeck / requested / … / sync`（若出现 `local`，说明该构建不认这些
   名字，仍是本机版）。**v1 的数字传参崩溃路径已经消除**（`type(event)=='string'` 才调用，且只传名字）。
2. 队友装**同一个 zip**，同一房间，看其角色是否播放同一动作；队友端由游戏原生解码触发，脚本不打印接收日志。
3. 若 `/ sync` 但队友看不到：说明这些表情事件不是游戏自动广播的集合，需走别的通道（如网络字典/RPC），
   目前尚未证伪或证实。

## 限制

- 所有玩家必须启用同一版本的 EmoteDeck 动作包（片段与 graph 都在包里）。
- F9 / 瞄准 / 失焦只在本机立即停止；队友端播完为止。
- 9 个被借用的原生表情事件在原版表情轮盘/相关动作里触发时，在装了本包的客户端上会变成对应的
  EmoteDeck 自定义动作（重定向的副作用）。
- 游戏更新若改动这些事件或动画图布局，需要重新取名称并重建。
