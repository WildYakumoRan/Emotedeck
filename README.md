# EmoteDeck · Release 2 | Windows x64

**模组 / Mod 1.2.0** · HELLDIVERS 2 Steam build **27243501** · HD2 Arsenal **0.36.2** · MDL3 **3.0.0-dev.70** · HD2 Data Hub **0.7.5**

作者 / Author **[AUTHOR_NAME]** · [原始发布页 / Original release]([ORIGINAL_RELEASE_URL]) · [问题反馈 / Support]([SUPPORT_URL])

[中文](#中文) · [English](#english) · [动捕来源 / Motion capture credits](#credits)

## 中文

**实时动捕**　启动编辑器，在左侧点「实时动捕」，选择全身或仅上身，再点「开启摄像头」。用 Chrome 或 Edge 授权摄像头，保持单人入镜。左侧显示检测骨架，右侧的角色实时跟随。帧率是采样目标，右上角显示实际处理帧率和单帧用时。建议从 20 fps 开始。

点「开始录制」，默认倒计时 3 秒。点「结束录制」后命名并点「添加到备选库」，即可编辑关键帧。每段最长 30 秒。若丢失跟踪超过 0.55 秒，系统保留最后一个有效帧之前的动作。关闭动捕窗口会丢弃还未添加的片段。切到后台会关闭摄像头。画面只在本机内存中处理，动作工程只保存关节数据和录制参数。

实时预览在编辑器内运行。要在游戏里使用，先给动作分配 1 至 9 号槽，导出模组并在 Arsenal 部署，再按 F8 选择动作。原槽位动作会留在备选库。

### 只想玩表情

1. 解压外层发布包。在 **Mods** 目录选一个 ZIP 原样导入 Arsenal。文件名带 **SkyHop-Flow** 的版本包含 SkyHop 和九个表情，另一个只提供表情。外层发布包包含编辑器，请将它与游戏模组 ZIP 区分开。
2. 准备 [HD2 Arsenal]([ARSENAL_URL]) 和 [MDL3 + HD2 Data Hub]([MDL3_HUB_URL])，两项另行安装。退出游戏，停用旧版 EmoteDeck、独立 SkyHop 以及其他替换角色动画图的包。同一配置只启用一个动作包。
3. 在 Arsenal 按 **所选动作包 → HD2 Data Hub → MDL3** 顺序部署。若后两项在同一安装包中，请同时勾选。通过 Steam 启动游戏，按 Esc，在 MDL3 菜单确认 EmoteDeck 和 Hub 已启用。
4. 进入任务，角色落地后按 **F8 → ↑ / ↓ 选择 → 右方向键播放**。多人舰桥中房主和客机均可打开菜单，播放需要 Hub 提供本机位置并匹配到唯一角色。**联机时，每位队友都要启用同一版本的 EmoteDeck 动作包**（见下文「联机同步」）。

| 按键 | 功能 |
| --- | --- |
| F8 | 打开或收起九项表情菜单 |
| ↑ / ↓ | 循环选择上一个或下一个表情 |
| → | 直接切入选中的动作，按设定时长自动结束 |
| F7 | 重播最近一次表情，首次使用播放第 1 格 |
| F9 | 立即停止、取消待播放请求并关闭菜单 |

### 联机同步

队友能看到动作的条件：每位玩家都启用**同一版本**的 EmoteDeck（同一个构建 27243501）。不添加模型或贴图；片段和改过的动画图都在这一个包里，双方各装一份即可。

F8 触发时不再直接发出模组私有事件（私有哈希不在游戏的网络动画字典里，只会本机生效）。模组改为发出游戏原生的 9 个表情事件（胜利姿势起始事件）：它们在修改后的动画图里被重定向到 EmoteDeck 的 9 个状态，所以本机照常播放；同时游戏自己的网络层会广播该事件（rpc_animation_event_broadcast），队友端解码后在对应角色副本上触发同一事件，进入同一个状态并播放同一片段。

已知限制：F9、瞄准或失焦等打断只在本机立即结束，队友端的片段会播放到自然结束；没装同包的队友看不到自定义动作，只会按原版播放那个胜利姿势；游戏更新若改动网络动画事件表，需要重新适配。同房间两台机器的实际可见性仍需实机确认。

默认顺序为挥手、鼓掌、比心、耸肩、欢呼、屈膝礼、捂脸、招手、展臂舞。角色仍由游戏控制位移。瞄准、冻结输入或切出窗口会中止播放。角色重叠时请稍微分开再试。游戏更新后先核对构建号。若出现“缺少表情事件”，检查动画图冲突和部署顺序，重新部署后重启游戏。排查日志可在 C:\ProgramData\MDL\Helldivers2\Logs\MDL.log 搜索 EmoteDeck。卸载时停用动作包，恢复之前的模组组合并重新部署。

### 动作编辑器

1. 将整个发布包解压到可写目录，双击 **Start-EmoteDeck.cmd**。运行时、三维预览和动捕模型已内置，无需安装 Python。保留命令窗口，浏览器未自动打开时访问 [本地编辑器](http://127.0.0.1:18779/emotes.html)。右上角 Language 可切换语言。保存后关闭命令窗口即退出服务。
2. **分配九格**。点击九宫格，使用“从动作库选择”替换，或选备选动作后指定右侧“表情槽位”。已携带动作之间可以换位。每次打包固定带九个，备选动作留在工程中。“恢复默认分配”可找回原九格。
3. **编辑动作**。新建或复制动作，右侧重命名，设置 0.4–30 秒，选择“全身”控制上下身，或“仅上身”保留步态。游戏菜单显示名称前 10 个可打印字符。
4. **关键帧**。暂停并拖动时间轴，左键选关节，开启“自动关键帧”，拖动旋转环或输入局部旋转。也可点“◆ 添加关键帧”。切到下一时刻调整姿态，播放检查过渡。选已有帧，填秒数后点“移动到该秒”，或删除当前帧。关闭自动关键帧可整段调整。Ctrl+Z 撤销，Ctrl+Shift+Z 重做。每个关节另有局部平移轨道：切到“平移轨道”后拖动箭头或输入米数。“整体平移”用世界坐标移动全部骨骼，可在时间轴上打关键帧，并在贴地之后叠加。勾选“脚底贴地（硬约束）”时，预览和导出会自动调整躯干高度，使最低脚底贴住初始地面且不会穿地；该约束可按动作关闭。
5. **单目动捕**。导入 MP4、MOV、WebM 或 AVI（最多 384 MiB），或授权摄像头录制。建议固定机位、单人全身入镜，从 20 Hz 开始。选取最长 30 秒，点“提取动作”，预览后“添加到时间轴”，修正肩肘、膝脚和遮挡处，指定槽位。视频在本机解码，导出包只带动画和工程数据。手指、面部、脚底锁定和真实位移需另行处理。
6. **保存和部署**。保存工程，备份 app/EmoteDeck/projects 整个目录以保留导入源文件。导出菜单可保存工程 JSON、GLB、单段 .animation，或生成 MDL3 仅表情 / 联合动作包。联合版使用随包的 SkyHop Flow 快照。ZIP 位于 app/EmoteDeck/exports。退出游戏，在 Arsenal 替换旧动作包、重新部署并重启。公开版使用手动导入，开发工作区的联合快速部署仅适用于原机配置。

### 转载

允许搬运到 **AyakaMods**。请在发布页显著注明作者 **[AUTHOR_NAME]**，提供可点击的原始发布链接 **[ORIGINAL_RELEASE_URL]**，保留本说明、动捕署名和第三方许可。修改版请标注修改者和改动内容。

## English

**Live capture**　Click Live in the editor, choose Full body or Upper body, then Open camera. Allow camera access in Chrome or Edge. Keep one person in view. The left pane shows tracked joints and the rig follows live on the right. Start with a target of 20 fps. The top right shows measured frame rate and processing time.

Click Record for a three-second countdown, then Finish. Name the take and click Add to library to edit its keyframes. Each take runs up to 30 seconds. A tracking gap longer than 0.55 seconds ends the take at the last valid frame. Closing the dialog discards an unsaved take. Hiding the tab stops the camera. Frames are processed locally in memory. Only joint data and capture settings are saved.

Live preview runs inside the editor. To play a take in game, assign it to a slot from 1 to 9, export the mod, deploy in Arsenal and press F8. The previous action stays in the library.

### Install and play

1. Extract the outer release archive. Import **one unopened ZIP from Mods** into [HD2 Arsenal]([ARSENAL_URL]). Choose **SkyHop-Flow** for SkyHop plus nine emotes, or the plain EmoteDeck ZIP for emotes alone.
2. Install [MDL3 and HD2 Data Hub]([MDL3_HUB_URL]) separately. Close the game. Disable prior EmoteDeck releases, standalone SkyHop and other mods replacing the avatar animation graph.
3. Deploy in this order **selected animation pack → HD2 Data Hub → MDL3**. Enable both components if the loader includes the Hub. Launch through Steam. Press Esc and check that EmoteDeck and the Hub are enabled in MDL3.
4. After landing in a mission, press **F8**, select with **↑ / ↓**, then press **→**. Hosts and guests can open the menu aboard a shared ship. Playback requires a fresh local position from the Hub and a unique avatar match. **For multiplayer every player must enable the same EmoteDeck version** (see Multiplayer sync below).

| Key | Action |
| --- | --- |
| F8 | Open or close the nine-emote menu |
| ↑ / ↓ | Cycle through slots |
| → | Trigger the selected emote immediately. Playback ends at its configured duration. |
| F7 | Replay the last emote, initially slot 1 |
| F9 | Stop playback, cancel a pending request and close the menu |

### Multiplayer sync

For teammates to see an emote, every player must enable the **same version** of the EmoteDeck pack on build 27243501. No model or texture assets are added; the clips and the modified animation graph travel in that one pack, so each side just has the same animation pack.

Pressing F8 no longer emits the private EmoteDeck event (its hash is not in the game's network animation dictionary, so it only ever played locally). The mod now emits nine native emote events (victory-pose start events). The modified graph routes them to the EmoteDeck states, so local playback is unchanged, and the game's own networking broadcasts the event (rpc_animation_event_broadcast); a teammate's client decodes it, fires it on its copy of the avatar and lands in the same state and clip.

Known limits: F9, aiming or losing focus only stops playback locally; the teammate's copy plays the clip to its natural end. A player without the same pack does not see the custom motion and plays the vanilla victory pose instead. A game update that changes the network animation table needs a new mapping. Visibility on two PCs in one lobby still needs a live check.

Defaults in order are Wave, Clap, Heart, Shrug, Cheer, Curtsy, Facepalm, Beckon and Open-arm Dance. The game controls movement. Aiming, frozen input and losing window focus end playback. Move apart if avatars overlap. Check the Steam build after game updates. For missing events, check graph conflicts and deployment order, redeploy and restart. Search C:\ProgramData\MDL\Helldivers2\Logs\MDL.log for EmoteDeck. To uninstall, disable the pack, restore your previous mod selection and redeploy.

### Motion editor

1. Extract everything to a writable folder. Double-click **Start-EmoteDeck.cmd**. The runtime, 3D viewer and pose model are bundled. No separate Python installation is required. Keep the console open. If needed, open the [local editor](http://127.0.0.1:18779/emotes.html) manually. Select English under Language. Save before closing the console to stop the server.
2. **Loadout**. Click a grid slot and pick a replacement from the library, or select a spare action and assign its slot in the inspector. Swap equipped actions or restore the default loadout. Fill all nine slots. Spare actions remain in the project.
3. **Edit**. Create or duplicate an action, rename it and set its duration to 0.4–30 seconds. Use full body for arms and legs or upper body to preserve locomotion. The menu shows the first ten printable characters.
4. **Keyframes**. Pause, scrub to a time and select a joint. Enable automatic keyframes and drag a rotation ring or enter local angles. You can also add a key manually. Change the pose at another time and preview the interpolation. Select a key to move it to a specific second or delete it. Disable automatic keyframes to adjust the entire track. Undo with Ctrl+Z and redo with Ctrl+Shift+Z. Each joint also has a local translation track: switch to Translation to drag the arrows or type metres. Whole translation moves every bone in world space, is keyframeable and is applied after grounding. With Ground lock (hard constraint) enabled, preview and export shift the torso so the lowest sole stays on the initial ground plane without penetrating it; it can be disabled per action.
5. **Motion capture**. Import MP4, MOV, WebM or AVI up to 384 MiB, or grant camera access to record. Start at 20 Hz with a stationary camera and one person fully visible. Select up to 30 seconds, extract motion, preview and add it to the timeline. Correct obscured joints and assign a slot. Video is decoded locally. The mod carries animation and project data. Finger motion, facial expressions, foot locking and root translation require separate work.
6. **Save and deploy**. Back up app/EmoteDeck/projects including imported sources. Export project JSON, GLB, a single .animation, or an emote-only or combined MDL3 ZIP. The combined option uses the bundled SkyHop Flow snapshot. Find ZIPs in app/EmoteDeck/exports. Close the game, replace the old pack in Arsenal, deploy and restart. The portable edition uses manual import. The development workspace also supports quick deployment with its original machine profile.

### Redistribution

Reposting on **AyakaMods** is permitted with prominent author credit **[AUTHOR_NAME]** and a clickable link to **[ORIGINAL_RELEASE_URL]**. Keep this README, motion capture credits and third-party notices. Identify the editor and changes for modified releases.

<a id="credits"></a>
## 动捕来源与技术署名 / Motion capture credits

- **[SkyHop Motion Lab]([SKYHOP_SOURCE_URL]) — [SKYHOP_AUTHOR]**。EmoteDeck 复用其动作编辑器、骨架重定向和单目动捕流程。EmoteDeck adapts its editor, rig retargeting and single-camera capture pipeline.
- **Google MediaPipe 0.10.35** · [Pose Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker/python) · [BlazePose, Bazarevsky et al.](https://arxiv.org/abs/2006.10204) · [Full model](https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/1/pose_landmarker_full.task). 单人 33 点姿态估计，使用随包的 pose_landmarker_full.task。The bundled model estimates 33 body landmarks for one person.
- [HybrIK, Li et al.](https://arxiv.org/abs/2011.14672) 提供方向与扭转分离的思路，SkyHop 使用几何约束求关节旋转。HybrIK inspired the swing–twist decomposition. SkyHop solves rotations with geometric constraints.
- [One Euro Filter, Casiez, Roussel & Vogel](https://gery.casiez.net/1euro/) 提供自适应平滑方法。The capture pipeline adapts this speed-sensitive filter to smooth motion.
- [PyAV 17.1.0](https://pyav.org/) / [FFmpeg](https://ffmpeg.org/) 用于本地解码， [Three.js 0.180.0](https://threejs.org/) 用于三维预览。PyAV and FFmpeg decode video locally. Three.js renders the preview. 第三方许可随对应组件保存。Third-party notices accompany the bundled components.
