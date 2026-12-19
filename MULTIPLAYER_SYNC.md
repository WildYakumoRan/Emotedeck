# EmoteDeck 联机同步：调查与实现

适用 Steam build **27243501**、MDL3 dev.70 + HD2 Data Hub 0.7.5（当前 Arsenal 里用的是 MDL3 3.6.0-dev.1）。

## EmoteDeck 是什么

- 它不是一个独立游戏功能，而是「表情包 + 播放器」：
  - 一个改过的 `avatar_helldiver` 动画状态机（`.patch_0` 里的 graph 资源），在 layer 8 追加了 9 个状态
    （solo 图 380→389，带 SkyHop 的联合图 392→401），每个状态绑定一个自制的 `.animation` 片段。
  - 一份 `emotes.lua`（MDL3 addon）：每帧轮询 F7/F8/F9/方向键和 HD2Data Hub 的玩家数据，匹配到本机角色后
    调 `stingray.Unit.animation_event(unit, "emotedeck_27243501_N")`；F9 发 `..._stop`。
  - 编辑器（动捕、关键帧、导出）负责生成上面两样东西。
- 骨骼动画片段是 91 根标准 Helldiver 骨骼的局部旋转/平移轨道，没有模型、贴图、声音或额外资源类型。

## 队友为什么看不到（已确认的根因）

1. `Unit.animation_event(unit, event)` 是本地动画状态机事件，只改调用者这台机器的角色状态；
   EmoteDeck 从来没有发过任何网络消息。
2. 它用的 9 个事件名 `emotedeck_27243501_1..9`（以及 `stop`/`end`）只是自己造的事件哈希，
   **不在游戏的网络动画字典里**（build 27243501 共 4,119 条，13-bit 索引）。
   游戏在广播动画事件前要拿事件查这个字典取索引，查不到的私有事件不会上线。
3. 就算把事件发出去，没装同一动作包的队友也没有那 9 个自定义片段和 graph 改链，无从播放。

## 游戏的同步通道（静态证据）

- 网络配置（`network-4804…` 字符串表，build 27243501）中有：
  `rpc_animation_event_broadcast`（id `0xD1FB45A4`，参数：`entity` 15-bit、`animation_event` 13-bit、`bool`），
  以及同族的 `rpc_animation_event`、`rpc_animation_event_with_params`、`rpc_animation_event_speed/duration`、
  `rpc_request_play_animation_event_synced` 等。
- 对 build 27243501 的 `data/game/game.dll` 离线解密后（THEIA 页解密，产物 sha256
  `6b4dabee…04fe2`）可以读到：
  - `.data` 里 `0x2e74330` 起有 26 行、每行 56 字节的胜利姿势表；行 +8 是 `start_event`，
    例如第 25 行 `0xd3cbf800`（Target Sighted）的 `start_event = 0x0942eb3a`。
  - `0x11b117d` 是对这张表的 26 行线性查找（按类型哈希返回行号）。
  - 当前 380 状态的原版 graph（sha256 `727e2a…2e2f01`）里，25 个 `start_event` 出现在全部 380 条
    layer-8 记录的事件表中，各自只指向一个原版胜利姿势状态（例如 `0x0942eb3a` → 188）。
    （第 26 个 `0x2106e2e4` 没被 graph 引用。）
- 公开资料（Nexus 的 «Griddy - Standalone Emote for HellForge» 说明）描述的机制一致：
  游戏用一份「native network animation dictionary」把动画事件编码成 13-bit 索引发送、对端解码回事件哈希。

由此得到的方案：**不要发明新事件，直接借用游戏自己的、已经在网络字典里的表情事件**。把原版 9 个胜利姿势
`start_event` 在改过的 graph 里重定向到 EmoteDeck 的 9 个自定义状态；F8 菜单改为发这 9 个原生事件。
发送端：游戏按原版逻辑把事件编码广播；接收端：原版解码 → 对该角色副本 `animation_event(原生事件)` →
接收端的 EmoteDeck graph 也把那 9 个事件重定向到同一自定义状态 → 播放同一个片段。

## 代码改动

| 文件 | 改动 |
| --- | --- |
| `routes.py` | 新增 `VICTORY_EVENTS`（26 行 start_event）、`SYNC`（前 9 个）；`extend(old, routes, redirects)` 把记录里已有事件的 link 目标改到 `first+i`（保留原哈希与淡入时间）；`build()` 对全部 380 条原版记录和 9 条自定义记录都做重定向并逐条校验；全局事件表不变（仍是原 1422 条 + 11 条自有事件）。 |
| `deck.py` | `script()` 的 `DECK` 配置增加 `sync = routes.SYNC`（写进 build-report 的 `script.sync`）。 |
| `emotes.lua` | 新增 `trigger(unit,index)`：先试 `DECK.sync[index]`（数值事件哈希，`pcall` 包住 `has_animation_event`/`animation_event`），成功则日志 `... / sync`；不成功退回私有事件（日志 `... / local`，至少本机能播）。`emit` 改为 `pcall` 安全调用。 |
| `test_deck.py` | 模拟器支持数值同步事件；期望串改为 `syncN`；新增 `test_native_sync_routes`（全部记录 9 条重定向 + 原有自制事件不变）与 `test_local_fallback_without_sync_event`。 |
| `README.md` | 新增「联机同步 / Multiplayer sync」说明与限制。 |
| `dist/EmoteDeck-1.2.0-27243501.zip`、`dist/EmoteDeck-SkyHop-Flow-1.2.0-27243501.zip` | 用改后代码重建（默认 9 动作）。 |
| `exports/EmoteDeck-sync-20261219-224424-9adb5105.zip` | **用你当前工程（projects/autosave.json 的 9 个动作）导出的新包**，可直接导入 Arsenal。片段与 21:01 的旧导出逐字节相同，只换了 graph 与脚本。 |
| `dist/EmoteDeck-Live-R7/app/EmoteDeck/{routes.py,deck.py,emotes.lua,README.md}` | 便携编辑器同步应用同一改动（MacDonaLd3 版 deck.py 的 loader/版本字段保留）。 |

## 已验证 / 未验证

已验证（离线）：

- `python -m unittest test_deck`：16 项全过（含新的重定向与回退测试）；`test_gestures`、`test_extended`、
  `test_import`、`test_library` 通过。
- 新导出包内：389 条 layer-8 记录对 9 条 `SYNC` 事件的目标全部等于 `first+i`；9 个自定义状态的 state 哈希与
  clip 资源指向不变；全局事件 id 1433 条 = 原 1422 + 11 条自有事件；9 段 clip 与旧导出逐字节相同。
- 脚本里确有 `trigger` / `DECK.sync`，build-report 的 `script.sync == routes.SYNC`。

**未验证（需要两台机器、同一房间）：**

1. 游戏是否会因为我们从 Lua 发起的 `animation_event(数值哈希)` 而走原生广播。
   （依据：网络字典 4119 条覆盖大量事件，Griddy 仅补字典即可编码 → 推测游戏在动画事件出口统一编码广播。）
2. 本版本引擎是否接受数值事件哈希。已做回退：不接受时本机仍正常，日志显示 `/ local`。
3. 接收端解码后是否确实落到改过的 graph 上（第二次实机确认）。

## 怎么试

1. 退出游戏，在 Arsenal 导入 `exports/EmoteDeck-sync-20261219-224424-9adb5105.zip`，替换旧的
   EmoteDeck 包，重新 Deploy 后启动。（队友也装**同一个** zip。）
2. 进任务后按 F8 → 选择 → →。本机正常播放。
3. 搜 `C:\ProgramData\MDL\Helldivers2\Logs\MDL.log` 里的 `EmoteDeck / requested`：
   - `... / sync`：发出了原生同步事件（若队友仍看不到，问题就在广播/接收环节）。
   - `... / local`：此版本不接受数值事件哈希，回退到了私有事件（本机可见，队友不可见）。
4. 让队友把同一份 `MDL.log` 留存，查看是否出现收到该事件后的 `state confirmed` 之类记录（目前脚本只在
   本机确认状态，接收端由游戏原生解码触发，脚本不打印；可用角色动作观察）。

## 限制

- 所有玩家必须装**同一个** EmoteDeck 动作包（片段与 graph 都在包里；事件本身不带动画数据）。
  没装的队友只会按原版播放被借用的那个胜利姿势动画（其本地 graph 未改）。
- F9 / 瞄准 / 失焦只在本机立即停止；队友端的片段会自然播完再退出。
- 9 个被借用的原生胜利姿势在原版表情轮盘/结算姿势里若被触发，在装了本包的客户端上会变成对应的
  EmoteDeck 自定义动作（这是重定向的副作用）。
- 游戏更新若改动 `game.dll` 的胜利表 / 网络字典 / graph 状态布局，需要按新 build 重新取 start_event 并重导。
